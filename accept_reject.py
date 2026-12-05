"""Prihvatanje, odbijanje i mrežna obrada VoIP poziva.

AcceptReject koristi zajednički VoIPClient objekat. Ne kreira
novu evidenciju poziva, već kroz njegove komponente obrađuje
INVITE, ACK, odgovore i korisničku odluku accept/reject.

SIPMessage koristi pretpostavljeni interfejs parse/serialize.
Prijem je namijenjen trenutnim signalizacijskim porukama bez
tijela, završenim praznim redom. Ne čita tijelo poruke prema
Content-Length zaglavlju i nema ograničenje veličine zaglavlja.

Vremenska ograničenja zadržana su iz postojeće implementacije:
60 sekundi za korisničku odluku i 70 sekundi za klijentske veze.
Zaseban timeout zadatak treba uskladiti ta pravila u cijelom sistemu.
"""

import socket
import threading

from sip import SIPMessage


class AcceptReject:
    """Poveži odluke korisnika, odgovore i mrežnu obradu poziva.

    Attributes:
        client (VoIPClient): Zajedničko stanje i komponente.
        decision_handlers (dict): Obrada ACCEPT i REJECT odluka.
        ok_handlers (dict): Obrada 200 OK prema stanju operacije.
    """

    def __init__(self, client):

        """Poveži obradu sa zajedničkim klijentom.

        Args:
            client (VoIPClient): Klijent s već kreiranim end_call i
                hold_resume komponentama te stanjem poziva.
        """
        self.client = client

        # Dispatcher za odluku korisnika
        self.decision_handlers = {
            "ACCEPT": self.complete_accept,
            "REJECT": self.complete_reject
        }

        # Dispatcher za razlicita znacenja 200 OK
        self.ok_handlers = {
            "CALLING": self.confirm_accept,
            "RINGING": self.confirm_accept,
            "HOLD_PENDING": self.client.hold_resume.handle_confirmation,
            "RESUME_PENDING": self.client.hold_resume.handle_confirmation,
            "BYE_PENDING": self.client.end_call.handle_confirmation
        }

    # Prijem kompletne signalizacijske poruke
    def receive_message(self, connection):

        """Primi jednu poruku bez tijela i pretvori je u SIPMessage.

        Čitanje do praznog reda zadržava narednu poruku u soketu.
        Podržani su LF i CRLF završeci redova.

        Args:
            connection (socket.socket): Povezani TCP soket.

        Returns:
            SIPMessage: Parsirana poruka.

        Raises:
            ConnectionError: Ako veza završi prije kraja poruke.
            OSError: Ako prijem ne uspije ili istekne socket timeout.
            UnicodeError: Ako primljeni tekst nije ispravan UTF-8.
            ValueError: Ako parser prijavi neispravan format.
        """
        data = bytearray()

        while b"\n\n" not in data and b"\r\n\r\n" not in data:

            chunk = connection.recv(1)

            if not chunk:
                raise ConnectionError(
                    "Veza prekinuta prije prijema poruke."
                )

            data.extend(chunk)

        return SIPMessage.parse(
            data.decode("utf-8")
        )

    # Provjera podataka primljene poruke
    def valid_message(self, message):

        """Provjeri pripada li poruka tekućem pozivu.

        Args:
            message (SIPMessage): Poruka za provjeru.

        Returns:
            bool: Poklapanje Call-ID, From i To zaglavlja.

        Note:
            Provjera identiteta sama ne provjerava dozvoljeno stanje.
            Konkretni handler mora provjeriti i stanje operacije.
        """
        with self.client.lock:

            return (
                self.client.call_id is not None
                and message.headers.get("Call-ID") == self.client.call_id
                and message.headers.get("From") == self.client.peer
                and message.headers.get("To") == self.client.username
            )

    # Prihvatanje dolaznog poziva
    def accept_call(self):

        """Zabilježi prihvatanje i obavijesti nit dolaznog poziva.

        Returns:
            bool: True samo ako je klijent bio u stanju INCOMING.
        """
        with self.client.lock:

            if self.client.state != "INCOMING":
                print("Nema dolaznog poziva.")
                return False

            self.client.decision = "ACCEPT"
            self.client.state = "CONNECTING"
            self.client.event.set()

        return True

    # Odbijanje dolaznog poziva
    def reject_call(self):

        """Zabilježi odbijanje i obavijesti nit dolaznog poziva.

        Returns:
            bool: True samo ako je klijent bio u stanju INCOMING.
        """
        with self.client.lock:

            if self.client.state != "INCOMING":
                print("Nema dolaznog poziva.")
                return False

            self.client.decision = "REJECT"
            self.client.state = "CONNECTING"
            self.client.event.set()

        return True

    # Obrada dolaznog INVITE zahtjeva
    def handle_invite(self, connection, message):

        """Obradi dolazni poziv i sačekaj korisničku odluku.

        Zvonjenje i provjeru zauzeća delegira CallRinging komponenti.
        Nezavršenu uspostavu čisti pri izlasku, ali čuva već
        uspostavljeni poziv čak i ako je u međuvremenu stavljen na čekanje.

        Args:
            connection (socket.socket): Veza koju pozivalac održava otvorenom.
            message (SIPMessage): INVITE zahtjev.

        Returns:
            bool: Rezultat odabrane obrade prihvatanja ili odbijanja.

        Raises:
            OSError: Ako mrežna razmjena ne uspije.
            UnicodeError: Ako obrada UTF-8 teksta ne uspije.
            ValueError: Ako poruka ili komanda nisu prihvatljive.
        """
        accepted = self.client.call_ringing.handle_invite(
            connection, message
        )

        if not accepted:
            return False

        call_id = message.headers.get("Call-ID")
        caller = message.headers.get("From")

        try:

            # Cekanje odluke korisnika
            if not self.client.event.wait(timeout=60):

                print("Vrijeme za odgovor je isteklo.")

                return self.complete_reject(
                    connection, call_id, caller
                )

            with self.client.lock:
                decision = self.client.decision

            handler = self.decision_handlers.get(decision)

            if handler is None:
                return False

            return handler(connection, call_id, caller)

        finally:

            with self.client.lock:

                should_reset = (
                    self.client.call_id == call_id
                    and self.client.state in ("INCOMING", "CONNECTING")
                )

            if should_reset:

                self.client.reset_call(
                    expected_call_id=call_id
                )

    # Slanje potvrde prihvatanja poziva
    def complete_accept(self, connection, call_id, caller):

        """Pošalji 200 OK i obradi potvrdu sa iste veze.

        Args:
            connection (socket.socket): Veza s pozivaocem.
            call_id (str): Identifikator dolaznog poziva.
            caller (str): Korisničko ime pozivaoca.

        Returns:
            object: Rezultat dispatchera za primljenu potvrdu.

        Raises:
            OSError: Ako slanje ili prijem ne uspije.
            UnicodeError: Ako UTF-8 obrada ne uspije.
            ValueError: Ako parsiranje ili dispatch ne uspije.
        """
        response = self.client.call_ringing.create_message(
            "200 OK", call_id, caller
        )

        self.client.call_ringing.send_message(
            connection, response
        )

        acknowledgment = self.receive_message(connection)

        return self.client.dispatch(
            connection, acknowledgment
        )

    # Slanje odgovora za odbijanje poziva
    def complete_reject(self, connection, call_id, caller):

        """Pošalji 603 Decline i očisti odgovarajući poziv.

        Args:
            connection (socket.socket): Veza s pozivaocem.
            call_id (str): Identifikator poziva za odbijanje.
            caller (str): Korisničko ime pozivaoca.

        Returns:
            bool: False, jer poziv nije uspostavljen.

        Raises:
            OSError: Ako slanje odgovora ne uspije.
            UnicodeError: Ako kodiranje odgovora ne uspije.
        """
        response = self.client.call_ringing.create_message(
            "603 Decline", call_id, caller
        )

        self.client.call_ringing.send_message(
            connection, response
        )

        self.client.reset_call(
            expected_call_id=call_id
        )

        print("Poziv odbijen.")

        return False

    # Centralna obrada 200 OK poruke
    def handle_ok(self, connection, message):

        """Usmjeri 200 OK prema trenutnoj operaciji klijenta.

        Args:
            connection (socket.socket): Veza s drugim klijentom.
            message (SIPMessage): Primljeni odgovor 200 OK.

        Returns:
            bool: Rezultat handlera ili False za nepodržano stanje.

        Note:
            Call-ID i učesnike provjerava odabrani handler. Seq se
            trenutno ne koristi za razlikovanje pojedinačnih transakcija.
        """
        with self.client.lock:
            state = self.client.state

        handler = self.ok_handlers.get(state)

        if handler is None:
            return False

        return handler(connection, message)

    # Obrada potvrde prihvatanja odlaznog poziva
    def confirm_accept(self, connection, message):

        """Potvrdi prihvatanje odlaznog poziva slanjem ACK poruke.

        Args:
            connection (socket.socket): Veza s pozvanim korisnikom.
            message (SIPMessage): Odgovor 200 OK.

        Returns:
            bool: True nakon prelaska u ACTIVE, inače False.

        Raises:
            OSError: Ako slanje ACK poruke ne uspije.
            UnicodeError: Ako kodiranje ACK poruke ne uspije.
        """
        if not self.valid_message(message):
            return False

        call_id = message.headers.get("Call-ID")
        peer = message.headers.get("From")

        acknowledgment = self.client.call_ringing.create_message(
            "ACK", call_id, peer
        )

        self.client.call_ringing.send_message(
            connection, acknowledgment
        )

        with self.client.lock:

            if self.client.call_id != call_id:
                return False

            self.client.state = "ACTIVE"

        print("Poziv prihvacen.")
        print("Stanje: Aktivan")

        return True

    # Obrada ACK poruke
    def handle_ack(self, connection, message):

        """Prevedi prihvaćen dolazni poziv u ACTIVE.

        Args:
            connection (socket.socket): Veza; ovdje se ne koristi.
            message (SIPMessage): Potvrda ACK.

        Returns:
            bool: True za odgovarajući poziv u stanju CONNECTING
                i odluku ACCEPT, inače False.
        """
        if not self.valid_message(message):
            return False

        with self.client.lock:

            if (
                self.client.state != "CONNECTING"
                or self.client.decision != "ACCEPT"
                or self.client.call_id != message.headers.get("Call-ID")
            ):
                return False

            self.client.state = "ACTIVE"

        print("Poziv prihvacen.")
        print("Stanje: Aktivan")

        return True

    def _finish_outgoing_attempt(self, message, notification):
        """Završi samo odgovarajući pokušaj odlaznog poziva.

        Provjera i čišćenje izvode se pod istim zaključavanjem.
        Zakašnjeli odgovor ne smije obrisati uspostavljeni poziv.

        Args:
            message (SIPMessage): Odgovor za odlazni poziv.
            notification (str): Tekst obavijesti korisniku.

        Returns:
            bool: False, jer odgovor ne uspostavlja poziv.
        """
        with self.client.lock:
            valid = (
                self.client.state in ("CALLING", "RINGING")
                and self.client.call_id is not None
                and message.headers.get("Call-ID") == self.client.call_id
                and message.headers.get("From") == self.client.peer
                and message.headers.get("To") == self.client.username
            )

            if not valid:
                return False

            # reset_call sam zaključava isti nerekurzivni Lock,
            # pa podatke čistimo ovdje, dok već držimo zaključavanje.
            self.client.state = "IDLE"
            self.client.call_id = None
            self.client.peer = None
            self.client.decision = None
            self.client.event.clear()

        print(notification)
        return False

    def handle_reject(self, connection, message):
        """Obradi odbijanje tekućeg pokušaja odlaznog poziva.

        Args:
            connection (socket.socket): Veza; ovdje se ne koristi.
            message (SIPMessage): Odgovor 603 Decline.

        Returns:
            bool: False, bez uspostavljanja poziva.
        """
        return self._finish_outgoing_attempt(
            message,
            "Korisnik je odbio poziv.",
        )

    def handle_busy(self, connection, message):
        """Obradi zauzeće tokom pokušaja odlaznog poziva.

        Args:
            connection (socket.socket): Veza; ovdje se ne koristi.
            message (SIPMessage): Odgovor 486 Busy Here.

        Returns:
            bool: False, bez uspostavljanja poziva.
        """
        return self._finish_outgoing_attempt(
            message,
            "Korisnik je zauzet.",
        )

    # Obrada neispravnog zahtjeva
    def handle_bad_request(self, connection, message):

        """Prikaži odbijanje zahtjeva bez promjene stanja.

        Args:
            connection (socket.socket): Veza; ovdje se ne koristi.
            message (SIPMessage): Odgovor 400 Bad Request.

        Returns:
            bool: False. Pozivajući kod upravlja povratkom iz pending stanja.
        """
        print("Zahtjev nije prihvacen.")

        return False

    # Upucivanje poziva
    def make_call(self, target, address):

        """Uspostavi TCP vezu i obradi odgovore na odlazni poziv.

        Args:
            target (str): Korisničko ime pozvanog korisnika.
            address (tuple): IP adresa i TCP port primaoca.

        Returns:
            bool: Rezultat završnog handlera ili False nakon greške.

        Note:
            Metoda blokira tokom uspostavljanja. Korisnički interfejs
            treba je pokrenuti u zasebnoj niti. Veza se zatvara nakon
            uspostave ili neuspjeha, a kasnije komande koriste nove veze.
            OSError, ValueError i RuntimeError obrađuju se lokalno.
        """
        call_id = None

        try:

            with socket.socket(
                socket.AF_INET,
                socket.SOCK_STREAM
            ) as connection:

                connection.settimeout(70)
                connection.connect(address)

                call_id = self.client.call_ringing.initiate_call(
                    connection, target
                )

                while True:

                    response = self.receive_message(connection)

                    result = self.client.dispatch(
                        connection, response
                    )

                    with self.client.lock:

                        waiting = (
                            self.client.call_id == call_id
                            and self.client.state in (
                                "CALLING", "RINGING"
                            )
                        )

                    if not waiting:
                        return result

                    if result is False:
                        return False

        except (OSError, ValueError, RuntimeError) as error:

            print(f"Greska pri pozivanju: {error}")

            return False

        finally:

            with self.client.lock:

                should_reset = (
                    call_id is not None
                    and self.client.call_id == call_id
                    and self.client.state in (
                        "CALLING", "RINGING"
                    )
                )

            if should_reset:

                self.client.reset_call(
                    expected_call_id=call_id
                )

    # Obrada dolazne TCP konekcije
    def handle_connection(self, connection):

        """Obradi prihvaćenu vezu i zatvori je nakon handlera.

        Args:
            connection (socket.socket): Prihvaćeni TCP soket.

        Returns:
            object: Rezultat dispatchera ili False nakon obrađene greške.

        Note:
            INVITE handler sam čeka odluku i čita ACK. Greške tipa
            OSError i ValueError ispisuju se prije zatvaranja veze.
        """
        with connection:

            try:

                connection.settimeout(70)

                message = self.receive_message(connection)

                return self.client.dispatch(
                    connection, message
                )

            except (OSError, ValueError) as error:

                print(f"Greska: {error}")

                return False

    # Osluskivanje dolaznih poziva
    def listen(self, server_socket):

        """Prihvataj veze i obradi svaku u zasebnoj daemon niti.

        Args:
            server_socket (socket.socket): Već vezan soket u listen stanju.

        Note:
            Petlja završava kada accept prijavi OSError. Ova metoda
            ne vezuje port i ne registruje korisnika. Daemon niti
            ne predstavljaju potpun mehanizam urednog gašenja.
        """
        while True:

            try:

                connection, address = server_socket.accept()

            except OSError:
                break

            threading.Thread(
                target=self.handle_connection,
                args=(connection,),
                daemon=True
            ).start()
