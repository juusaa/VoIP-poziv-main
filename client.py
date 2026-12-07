"""VoIP klijent za registraciju i upravljanje stanjem poziva.

Klasa VoIPClient čuva identitet korisnika, adresu registrara
i zajedničko stanje poziva. Komunikacija s registrarom koristi
REGISTER i LOOKUP zahtjeve.

Obrada upućivanja poziva i zvonjenja delegirana je komponenti
CallRinging. Preostali moduli dodaju svoje metode u isti rječnik
handlers i koriste isto stanje klijenta.

Zavisnosti:
    sip.py:
        SIPMessage(command=..., headers=..., body=...)
        SIPMessage.parse(text) -> SIPMessage
        message.serialize() -> str

    call_ringing.py:
        CallRinging(client)
        handle_invite(connection, message)
        handle_ringing(connection, message)

    Interfejs SIPMessage.parse i serialize je pretpostavljen
    i mora se uskladiti sa stvarnom implementacijom US-04.

Ograničenja:
    Odgovor registrara prima se jednim recv(1024) pozivom.
    Pouzdano čitanje cijele TCP poruke i vremenska ograničenja
    treba uskladiti s ostatkom sistema.

    Ovaj modul ne pokreće server za dolazne pozive niti
    korisnički interfejs. Registracija sama ne otvara port
    naveden u Reply-To zaglavlju.

    Dispatcher registruje početak poziva, odgovore, završetak,
    čekanje i nastavak. Program za pokretanje i dalje mora
    pripremiti slušajući soket i korisnički interfejs.
"""

import socket
import threading

from call_ringing import CallRinging
from accept_reject import AcceptReject
from end_call import EndCall
from hold_resume import HoldResume
from sip import SIPMessage


REGISTRAR_IP = "127.0.0.1"
REGISTRAR_PORT = 5060


class VoIPClient:
    """Upravljaj identitetom, registracijom i stanjem poziva.

    Jedna instanca predstavlja jednog korisnika. Sve komponente
    upravljanja pozivom koriste ovaj objekat, čime se izbjegava
    vođenje više nezavisnih evidencija istog poziva.

    Attributes:
        username (str): Korisničko ime klijenta.
        listening_host (str): Adresa koju klijent prijavljuje
            registraru za prijem dolazne signalizacije.
        listening_port (int): Port za prijem dolaznih poziva.
        registrar_address (tuple): Adresa i port registrara.
        state (str): Trenutno stanje poziva, početno IDLE.
        call_id (str | None): Identifikator tekućeg poziva.
        peer (str | None): Korisničko ime drugog učesnika.
        decision (str | None): Odluka o dolaznom pozivu.
        lock: Zaključavanje zajedničkog stanja poziva.
        event: Događaj za obavještavanje o odluci korisnika.
        call_ringing (CallRinging): Obrada početka poziva.
        end_call (EndCall): Pronalaženje adrese i završetak poziva.
        hold_resume (HoldResume): Čekanje i nastavak poziva.
        accept_reject (AcceptReject): Uspostavljanje poziva i mrežni prijem.
        handlers (dict): Rječnik komandi i pripadajućih metoda.
    """

    def __init__(
        self,
        username,
        listening_port,
        listening_host="127.0.0.1",
        registrar_host=REGISTRAR_IP,
        registrar_port=REGISTRAR_PORT,
    ):
        """Pripremi klijenta bez pokretanja mrežne komunikacije.

        Args:
            username (str): Korisničko ime za registraciju.
            listening_port (int): Port klijentskog servera.
            listening_host (str): Adresa dostupna drugim
                klijentima. Za lokalne provjere koristi se
                127.0.0.1.
            registrar_host (str): Adresa registrara.
            registrar_port (int): TCP port registrara.
        """
        self.username = username
        self.listening_host = listening_host
        self.listening_port = listening_port
        self.registrar_address = (
            registrar_host,
            registrar_port,
        )

        # Sve komponente koriste iste podatke o tekućem pozivu.
        self.state = "IDLE"
        self.call_id = None
        self.peer = None
        self.decision = None

        # Mrežna obrada i korisnički interfejs mogu pristupati
        # stanju iz različitih niti.
        self.lock = threading.Lock()
        self.event = threading.Event()

        self.call_ringing = CallRinging(self)

        # AcceptReject u konstruktoru koristi ove komponente.
        self.end_call = EndCall(self)
        self.hold_resume = HoldResume(self)
        self.accept_reject = AcceptReject(self)

        # Svi handleri koriste isti objekat i stanje poziva.
        # INVITE ulazi kroz AcceptReject radi čekanja odluke.
        self.handlers = {
            "INVITE": self.accept_reject.handle_invite,
            "180 Ringing": self.call_ringing.handle_ringing,
            "200 OK": self.accept_reject.handle_ok,
            "ACK": self.accept_reject.handle_ack,
            "603 Decline": self.accept_reject.handle_reject,
            "486 Busy Here": self.accept_reject.handle_busy,
            "400 Bad Request": self.accept_reject.handle_bad_request,
            "302 Moved Temporarily": self.end_call.handle_lookup_success,
            "404 Not Found": self.end_call.handle_lookup_failure,
            "BYE": self.end_call.handle_bye,
            "HOLD": self.hold_resume.handle_hold,
            "RESUME": self.hold_resume.handle_resume,
        }

    def send_to_registrar(self, message):
        """Pošalji zahtjev registraru i vrati parsirani odgovor.

        Za svaki zahtjev otvara se nova TCP veza. Kontekstni
        menadžer zatvara soket i ako komunikacija izazove grešku.

        Args:
            message (SIPMessage): Zahtjev koji treba poslati.

        Returns:
            SIPMessage: Parsirani odgovor registrara.

        Raises:
            OSError: Ako povezivanje, slanje ili prijem ne uspije.
            ConnectionError: Ako registrar zatvori vezu bez
                odgovora.
            UnicodeError: Ako UTF-8 kodiranje ili dekodiranje
                ne uspije.
            ValueError: Ako parser ovim izuzetkom prijavi
                neispravan odgovor.

        Note:
            Greške se prosljeđuju pozivaocu. Korisnički interfejs
            odlučuje kako ih prikazati korisniku.
        """
        with socket.socket(
            socket.AF_INET,
            socket.SOCK_STREAM,
        ) as connection:
            connection.connect(self.registrar_address)
            connection.sendall(
                message.serialize().encode("utf-8")
            )

            raw_response = connection.recv(1024)

        if not raw_response:
            raise ConnectionError(
                "Registrar je zatvorio vezu bez odgovora."
            )

        return SIPMessage.parse(
            raw_response.decode("utf-8")
        )

    def register_user(self):
        """Prijavi korisničko ime i adresu klijenta registraru.

        Ponovna registracija istog imena ažurira adresu u
        trenutnoj implementaciji registrara.

        Returns:
            SIPMessage: Odgovor registrara. Za uspješnu
            registraciju očekuje se command jednak "200 OK".

        Raises:
            OSError: Ako mrežna komunikacija ne uspije.
            UnicodeError: Ako obrada UTF-8 teksta ne uspije.
            ValueError: Ako parsiranje odgovora ne uspije.
        """
        message = SIPMessage(
            command="REGISTER",
            headers={
                # Vrijednosti su zadržane iz prethodne verzije.
                # Nisu jedinstveni identifikatori registracija.
                "Call-ID": "100",
                "Seq": "1",
                "From": self.username,
                "To": "registrar",
                "Reply-To": (
                    f"{self.listening_host}:"
                    f"{self.listening_port}"
                ),
            },
            body="",
        )

        return self.send_to_registrar(message)

    def lookup_user(self, target_user):
        """Zatraži prijavljenu adresu drugog korisnika.

        Metoda samo pronalazi korisnika. Ne upućuje poziv
        i ne provjerava njegovu zauzetost ili dostupnost.

        Args:
            target_user (str): Korisničko ime koje se traži.

        Returns:
            SIPMessage: Odgovor registrara. Očekuje se
            "302 Moved Temporarily" sa Contact zaglavljem
            ili "404 Not Found" za nepoznatog korisnika.

        Raises:
            OSError: Ako mrežna komunikacija ne uspije.
            UnicodeError: Ako obrada UTF-8 teksta ne uspije.
            ValueError: Ako parsiranje odgovora ne uspije.
        """
        message = SIPMessage(
            command="LOOKUP",
            headers={
                "Call-ID": "200",
                "Seq": "1",
                "From": self.username,
                "To": target_user,
            },
            body="",
        )

        return self.send_to_registrar(message)

    def dispatch(self, connection, message):
        """Usmjeri klijentsku poruku na registrovani handler.

        Svi handleri primaju istu kombinaciju argumenata:
        connection i message. Ova metoda ne zatvara vezu.

        register_user i lookup_user vraćaju odgovor pozivaocu.
        EndCall.lookup_address prosljeđuje LOOKUP odgovor ovom
        dispatcheru, uz connection=None.

        Args:
            connection (socket.socket): Veza s drugim klijentom.
            message (SIPMessage): Parsirana signalizacijska poruka.

        Returns:
            object: Povratna vrijednost odabranog handlera.
                Značenje zavisi od konkretne operacije.
                INVITE handler obuhvata zvonjenje i čekanje odluke.
                LOOKUP handler vraća adresu ili None.

        Raises:
            ValueError: Ako komanda nema registrovan handler.
        """
        handler = self.handlers.get(message.command)

        if handler is None:
            raise ValueError(
                f"Nepodržana signalizacijska poruka: "
                f"{message.command}"
            )

        return handler(connection, message)

    def reset_call(self, expected_call_id=None):
        """Očisti podatke o pozivu i vrati klijenta u IDLE.

        Identifikator se može provjeriti prije čišćenja kako
        zakašnjela obrada starog poziva ne bi obrisala podatke
        nekog novog poziva.

        Args:
            expected_call_id (str | None): Ako je zadan, reset
                se izvršava samo za odgovarajući tekući poziv.

        Returns:
            bool: True ako je reset izvršen, inače False.

        Note:
            Metoda sama zaključava stanje. Ne pozivati je iz
            bloka koji već drži self.lock, jer threading.Lock
            nije rekurzivno zaključavanje.

            Čišćenje stanja ne zatvara sokete. Mrežni sloj
            odvojeno upravlja njihovim životnim ciklusom.
        """
        with self.lock:
            if (
                expected_call_id is not None
                and self.call_id != expected_call_id
            ):
                return False

            self.state = "IDLE"
            self.call_id = None
            self.peer = None
            self.decision = None
            self.event.clear()

        return True
