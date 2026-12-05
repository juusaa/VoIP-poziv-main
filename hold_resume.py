import socket


class HoldResume:

    STATE_NAMES = {
        "ACTIVE": "Aktivan",
        "HELD": "Na čekanju"
    }

    TRANSITIONS = {
        "HOLD": ("ACTIVE", "HELD", "HOLD_PENDING"),
        "RESUME": ("HELD", "ACTIVE", "RESUME_PENDING")
    }

    def __init__(self, client):
        self.client = client

    # Obrada primljene HOLD poruke
    def handle_hold(self, connection, message):

        return self.handle_state_change(
            connection, message, "HOLD"
        )

    # Obrada primljene RESUME poruke
    def handle_resume(self, connection, message):

        return self.handle_state_change(
            connection, message, "RESUME"
        )

    # Obrada promjene stanja poziva
    def handle_state_change(self, connection, message, command):

        expected, target, pending = self.TRANSITIONS[command]

        call_id = message.headers.get("Call-ID")
        sender = message.headers.get("From")

        with self.client.lock:

            valid = (
                self.client.state == expected
                and self.client.call_id == call_id
                and self.client.peer == sender
                and message.headers.get("To") == self.client.username
            )

            if valid:
                self.client.state = target

        if not valid:

            response = self.client.call_ringing.create_message(
                "400 Bad Request",
                call_id or "0",
                sender or "unknown"
            )

            self.client.call_ringing.send_message(
                connection, response
            )

            return False

        response = self.client.call_ringing.create_message(
            "200 OK", call_id, sender
        )

        try:
            self.client.call_ringing.send_message(
                connection, response
            )

        except OSError:

            with self.client.lock:
                if (
                    self.client.call_id == call_id
                    and self.client.state == target
                ):
                    self.client.state = expected

            raise

        print(f"Stanje: {self.STATE_NAMES[target]}")

        return True

    # Stavljanje poziva na cekanje
    def hold_call(self):

        return self.change_hold_state("HOLD")

    # Nastavljanje poziva
    def resume_call(self):

        return self.change_hold_state("RESUME")

    # Slanje zahtjeva za promjenu stanja
    def change_hold_state(self, command):

        expected, target, pending = self.TRANSITIONS[command]

        with self.client.lock:

            if self.client.state != expected:
                print("Komanda nije dozvoljena u trenutnom stanju.")
                return False

            call_id = self.client.call_id
            peer = self.client.peer

            self.client.state = pending

        try:

            address = self.client.end_call.lookup_address(peer)

            if address is None:
                return False

            with socket.socket(
                socket.AF_INET,
                socket.SOCK_STREAM
            ) as connection:

                connection.settimeout(5)
                connection.connect(address)

                message = self.client.call_ringing.create_message(
                    command, call_id, peer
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

            print(f"Greska pri promjeni stanja: {error}")
            return False

        finally:

            with self.client.lock:

                if (
                    self.client.call_id == call_id
                    and self.client.state == pending
                ):
                    self.client.state = expected

    # Obrada potvrde HOLD ili RESUME zahtjeva
    def handle_confirmation(self, connection, message):

        pending_transitions = {
            "HOLD_PENDING": "HELD",
            "RESUME_PENDING": "ACTIVE"
        }

        with self.client.lock:

            target = pending_transitions.get(
                self.client.state
            )

            valid = (
                target is not None
                and message.headers.get("Call-ID") == self.client.call_id
                and message.headers.get("From") == self.client.peer
                and message.headers.get("To") == self.client.username
            )

            if not valid:
                return False

            self.client.state = target

        print(f"Stanje: {self.STATE_NAMES[target]}")

        return True