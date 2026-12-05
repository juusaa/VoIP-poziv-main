import socket
import threading

from sip import SIPMessage


class AcceptReject:

    def __init__(self, client):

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

        with self.client.lock:

            return (
                self.client.call_id is not None
                and message.headers.get("Call-ID") == self.client.call_id
                and message.headers.get("From") == self.client.peer
                and message.headers.get("To") == self.client.username
            )

    # Prihvatanje dolaznog poziva
    def accept_call(self):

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
                    and self.client.state != "ACTIVE"
                )

            if should_reset:

                self.client.reset_call(
                    expected_call_id=call_id
                )

    # Slanje potvrde prihvatanja poziva
    def complete_accept(self, connection, call_id, caller):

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

        with self.client.lock:
            state = self.client.state

        handler = self.ok_handlers.get(state)

        if handler is None:
            return False

        return handler(connection, message)

    # Obrada potvrde prihvatanja odlaznog poziva
    def confirm_accept(self, connection, message):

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

    # Obrada odbijenog poziva
    def handle_reject(self, connection, message):

        if not self.valid_message(message):
            return False

        print("Korisnik je odbio poziv.")

        self.client.reset_call(
            expected_call_id=message.headers.get("Call-ID")
        )

        return False

    # Obrada zauzetog korisnika
    def handle_busy(self, connection, message):

        if not self.valid_message(message):
            return False

        print("Korisnik je zauzet.")

        self.client.reset_call(
            expected_call_id=message.headers.get("Call-ID")
        )

        return False

    # Obrada neispravnog zahtjeva
    def handle_bad_request(self, connection, message):

        print("Zahtjev nije prihvacen.")

        return False

    # Upucivanje poziva
    def make_call(self, target, address):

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