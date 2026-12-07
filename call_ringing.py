"""Obrada upućivanja poziva i zvonjenja.

Klasa CallRinging predstavlja dio funkcionalnosti VoIPClient
objekta. Ne vodi zasebnu evidenciju poziva, nego koristi
zajedničko stanje klijenta.

Podržane operacije:
    - kreiranje i slanje INVITE zahtjeva;
    - obrada dolaznog INVITE zahtjeva;
    - slanje i obrada odgovora 180 Ringing;
    - odgovor 486 Busy Here kada klijent nije slobodan.

SIPMessage upravlja formatom poruka. Ovaj modul ne parsira
tekst niti ručno sastavlja signalizacijske poruke.

Povezivanje:
    VoIPClient kreira jednu CallRinging instancu i dodaje njene
    metode u zajednički rječnik handlers.

    Omarova obrada prihvatanja i odbijanja nastavlja razmjenu
    nakon što handle_invite vrati True.

Ograničenja:
    Modul ne otvara niti zatvara TCP veze. Pozivajući kod
    upravlja njihovim životnim ciklusom i prijemom poruka.

    Pokretanje poziva ne podrazumijeva njegovo prihvatanje.
    Odgovori 200 OK, 603 Decline i 486 Busy Here te potvrda ACK
    povezuju se kroz preostale module refaktoringa.
"""

import uuid

from sip import SIPMessage


class CallRinging:
    """Obrađuj početak poziva koristeći zajednički klijent.

    Attributes:
        client (VoIPClient): Objekat koji posjeduje identitet,
            stanje poziva, identifikator, drugog učesnika
            i mehanizam zaključavanja.
    """

    def __init__(self, client):
        """Poveži komponentu s postojećim klijentom.

        Args:
            client (VoIPClient): Zajednički objekat klijenta.
        """
        self.client = client

    def create_message(self, command, call_id, target, seq="1"):
        """Kreiraj signalizacijsku poruku za drugog učesnika.

        Args:
            command (str): Zahtjev ili puna statusna linija.
            call_id (str): Identifikator poziva.
            target (str): Korisničko ime primaoca.
            seq (str): Vrijednost zaglavlja Seq.

        Returns:
            SIPMessage: Poruka s podacima o učesnicima poziva.
        """
        return SIPMessage(
            command=command,
            headers={
                "Call-ID": call_id,
                "Seq": seq,
                "From": self.client.username,
                "To": target,
            },
            body="",
        )

    def send_message(self, connection, message):
        """Pošalji poruku kroz već povezani TCP soket.

        Args:
            connection (socket.socket): Otvorena TCP veza.
            message (SIPMessage): Poruka za slanje.

        Raises:
            OSError: Ako slanje podataka ne uspije.
            UnicodeError: Ako UTF-8 kodiranje ne uspije.

        Note:
            Metoda ne zatvara vezu. Ona je potrebna i za
            nastavak uspostavljanja poziva.
        """
        connection.sendall(
            message.serialize().encode("utf-8")
        )

    def initiate_call(self, connection, target_user):
        """Pošalji INVITE i evidentiraj odlazni poziv.

        Provjera stanja i rezervisanje poziva izvode se pod
        istim zaključavanjem. Time dva istovremena pokušaja
        ne mogu oba preuzeti slobodnog klijenta.

        Args:
            connection (socket.socket): Već uspostavljena veza
                s ciljnim klijentom.
            target_user (str): Korisničko ime pozvanog korisnika.

        Returns:
            str: Generisani Call-ID.

        Raises:
            ValueError: Ako korisničko ime nije zadano ili
                korisnik pokušava pozvati samog sebe.
            RuntimeError: Ako klijent već ima poziv.
            OSError: Ako slanje INVITE poruke ne uspije.
            UnicodeError: Ako kodiranje poruke ne uspije.

        Note:
            Pozivajući kod nakon slanja treba primati odgovore
            i predavati ih zajedničkom dispatcheru.
        """
        if not target_user:
            raise ValueError("Nedostaje korisničko ime primaoca.")

        if target_user == self.client.username:
            raise ValueError("Ne možete pozvati sami sebe.")

        with self.client.lock:
            if self.client.state != "IDLE":
                raise RuntimeError("Već imate poziv.")

            call_id = str(uuid.uuid4())

            self.client.state = "CALLING"
            self.client.call_id = call_id
            self.client.peer = target_user

        try:
            message = self.create_message(
                "INVITE",
                call_id,
                target_user,
            )
            self.send_message(connection, message)
        except (OSError, UnicodeError):
            # Vraćamo samo poziv koji je ova metoda pokrenula.
            # Grešku prosljeđujemo mrežnom sloju radi prikaza.
            self.client.reset_call(expected_call_id=call_id)
            raise

        print(f"Pozivanje korisnika {target_user}...")
        print(f"Call-ID: {call_id}")

        return call_id

    def handle_invite(self, connection, message):
        """Obradi dolazni INVITE i pošalji odgovor.

        Slobodan klijent prelazi u INCOMING i šalje 180 Ringing.
        Zauzet klijent šalje 486 Busy Here bez promjene svog
        postojećeg poziva.

        Args:
            connection (socket.socket): Veza s pozivaocem.
            message (SIPMessage): Parsirani INVITE zahtjev.

        Returns:
            bool: True ako je evidentiran novi dolazni poziv,
            pa treba nastaviti čekanje odluke korisnika.
            False ako je zahtjev odbijen zbog zauzetosti.

        Raises:
            ValueError: Ako nedostaju podaci o pozivu ili
                poruka nije adresirana ovom klijentu.
            OSError: Ako slanje odgovora ne uspije.
            UnicodeError: Ako kodiranje odgovora ne uspije.
        """
        caller = message.headers.get("From")
        call_id = message.headers.get("Call-ID")
        target = message.headers.get("To")
        seq = message.headers.get("Seq", "1")

        if not caller or not call_id:
            raise ValueError("INVITE nema From ili Call-ID.")

        if target != self.client.username:
            raise ValueError("INVITE nije adresiran ovom klijentu.")

        with self.client.lock:
            busy = self.client.state != "IDLE"

            if not busy:
                self.client.state = "INCOMING"
                self.client.call_id = call_id
                self.client.peer = caller
                self.client.decision = None
                self.client.event.clear()

        # Slanje se obavlja izvan zaključanog bloka, kako
        # mrežna operacija ne bi držala zaključano stanje.
        if busy:
            response = self.create_message(
                "486 Busy Here",
                call_id,
                caller,
                seq,
            )
            self.send_message(connection, response)
            print("Novi poziv odbijen: Zauzet")
            return False

        try:
            response = self.create_message(
                "180 Ringing",
                call_id,
                caller,
                seq,
            )
            self.send_message(connection, response)
        except (OSError, UnicodeError):
            self.client.reset_call(expected_call_id=call_id)
            raise

        print(f"\nDolazni poziv od: {caller}")
        print(f"Call-ID: {call_id}")
        print("Unesite accept ili reject")

        return True

    def handle_ringing(self, connection, message):
        """Obradi obavijest o zvonjenju za tekući odlazni poziv.

        Args:
            connection (socket.socket): Veza s drugim klijentom.
                Argument je dio zajedničkog interfejsa handlera;
                ova metoda preko njega ne šalje podatke.
            message (SIPMessage): Odgovor 180 Ringing.

        Returns:
            bool: True ako je stanje promijenjeno u RINGING,
            odnosno False ako poruka nije primjenjiva.
        """
        with self.client.lock:
            matches_call = (
                self.client.call_id is not None
                and message.headers.get("Call-ID")
                == self.client.call_id
                and message.headers.get("From")
                == self.client.peer
                and message.headers.get("To")
                == self.client.username
            )

            allowed_state = self.client.state in (
                "CALLING",
                "RINGING",
            )

            if not matches_call or not allowed_state:
                return False

            self.client.state = "RINGING"

        print("Stanje: Zvoni")
        return True