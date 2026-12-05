import socket


class EndCall:

    def __init__(self, client):
        self.client = client

    # Pronalazenje adrese drugog korisnika
    def lookup_address(self, target):

        response = self.client.lookup_user(target)

        return self.client.dispatch(None, response)

    # Obrada uspjesnog LOOKUP odgovora
    def handle_lookup_success(self, connection, message):

        contact = message.headers.get("Contact")

        if not contact:
            return None

        ip, port = contact.rsplit(":", 1)

        return ip, int(port)

    # Obrada neuspjesnog LOOKUP odgovora
    def handle_lookup_failure(self, connection, message):

        print("Korisnik nije registrovan.")

        return None

    # Zavrsetak uspostavljenog poziva
    def end_call(self):

        with self.client.lock:

            if self.client.state not in ("ACTIVE", "HELD"):

                print("Nema aktivnog poziva.")
                return False

            previous_state = self.client.state
            call_id = self.client.call_id
            target = self.client.peer

            self.client.state = "BYE_PENDING"

        try:

            address = self.lookup_address(target)

            if address is None:
                return False

            with socket.socket(
                socket.AF_INET,
                socket.SOCK_STREAM
            ) as connection:

                connection.settimeout(5)
                connection.connect(address)

                message = self.client.call_ringing.create_message(
                    "BYE", call_id, target
                )

                self.client.call_ringing.send_message(
                    connection, message
                )

                response = self.client.accept_reject.receive_message(
                    connection
                )

                return self.client.dispatch(
                    connection, response
                )

        except (OSError, ValueError) as error:

            print(f"Greska pri zavrsetku poziva: {error}")
            return False

        finally:

            with self.client.lock:

                if (
                    self.client.call_id == call_id
                    and self.client.state == "BYE_PENDING"
                ):
                    self.client.state = previous_state

    # Obrada primljene BYE poruke
    def handle_bye(self, connection, message):

        caller = message.headers.get("From")
        call_id = message.headers.get("Call-ID")

        with self.client.lock:

            valid = (
                self.client.state in (
                    "ACTIVE",
                    "HELD",
                    "HOLD_PENDING",
                    "RESUME_PENDING",
                    "BYE_PENDING"
                )
                and self.client.call_id == call_id
                and self.client.peer == caller
                and message.headers.get("To") == self.client.username
            )

        if not valid:

            response = self.client.call_ringing.create_message(
                "400 Bad Request",
                call_id or "0",
                caller or "unknown"
            )

            self.client.call_ringing.send_message(
                connection, response
            )

            print("Neispravan zahtjev za zavrsetak poziva.")

            return False

        response = self.client.call_ringing.create_message(
            "200 OK", call_id, caller
        )

        self.client.call_ringing.send_message(
            connection, response
        )

        print(f"Korisnik {caller} je zavrsio poziv.")

        self.client.reset_call(
            expected_call_id=call_id
        )

        return True

    # Obrada potvrde zavrsetka poziva
    def handle_confirmation(self, connection, message):

        with self.client.lock:

            valid = (
                self.client.state == "BYE_PENDING"
                and message.headers.get("Call-ID") == self.client.call_id
                and message.headers.get("From") == self.client.peer
                and message.headers.get("To") == self.client.username
            )

            call_id = self.client.call_id

        if not valid:
            return False

        self.client.reset_call(
            expected_call_id=call_id
        )

        print("Poziv uspjesno zavrsen.")
        print("Stanje: Spreman")

        return True