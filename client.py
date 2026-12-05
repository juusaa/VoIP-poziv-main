"""Klijent za registraciju i pronalaženje VoIP korisnika.

Modul sadrži početnu klasu VoIPClient. Ona čuva identitet
korisnika, adresu za prijem poziva i adresu registrara.

U ovom koraku implementirana je komunikacija s registrarom.
Upravljanje pozivima dodaje se prilikom povezivanja ostalih
modula refaktorisanog sistema.

Pretpostavljeni interfejs klase iz sip.py:
    SIPMessage(command=..., headers=..., body=...)
    SIPMessage.parse(text) -> SIPMessage
    message.serialize() -> str

Ograničenja:
    Prijem odgovora koristi jedan recv(1024). Pouzdan prijem
    cijele TCP poruke i vremenska ograničenja treba uskladiti
    s ostatkom sistema.

    Registracija ne pokreće klijentski server. Prije registracije
    pozivajući kod treba pripremiti soket koji sluša na adresi
    navedenoj u Reply-To zaglavlju.
"""

import socket

from sip import SIPMessage


REGISTRAR_IP = "127.0.0.1"
REGISTRAR_PORT = 5060


class VoIPClient:
    """Upravljaj identitetom klijenta i zahtjevima registraru.

    Svaka instanca predstavlja jednog korisnika. Konfiguracija
    registrara i klijentske adrese čuva se u objektu, čime se
    omogućava korištenje različitih adresa bez izmjene metoda.

    Attributes:
        username (str): Korisničko ime klijenta.
        listening_host (str): Adresa koju klijent prijavljuje
            registraru za prijem dolazne signalizacije.
        listening_port (int): Port za prijem dolaznih poziva.
        registrar_address (tuple): IP adresa i port registrara.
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
            kasnije odlučuje kako ih prikazati korisniku.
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
                # Fiksne vrijednosti zadržane su radi
                # kompatibilnosti s prethodnom iteracijom.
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

        Ova metoda samo pronalazi korisnika. Ne upućuje poziv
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