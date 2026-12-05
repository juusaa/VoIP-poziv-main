import socket


class HoldResumeMixin:

    # Nazivi stanja za prikaz korisniku
    STATE_NAMES = {
        "ACTIVE": "Aktivan",
        "HELD": "Na čekanju"
    }

    # Dozvoljeni prelazi izmedju stanja
    TRANSITIONS = {
        "HOLD": ("ACTIVE", "HELD", "HOLD_PENDING"),
        "RESUME": ("HELD", "ACTIVE", "RESUME_PENDING"),
    }

    # Obrada primljene HOLD poruke
    def handle_hold(self, message, conn):

        return self._handle_state_change(
            message, conn, "HOLD"
        )

    # Obrada primljene RESUME poruke
    def handle_resume(self, message, conn):

        return self._handle_state_change(
            message, conn, "RESUME"
        )

    # Zajednicka metoda za obradu promjene stanja
    def _handle_state_change(self, message, conn, command):

        expected, target, pending = self.TRANSITIONS[command]

        with self.lock:

            valid = (
                self.state == expected
                and self._valid_peer_message(message)
            )

            if valid:
                self.state = target

        # Neispravna komanda za trenutno stanje
        if not valid:

            self.send_message(
                conn,
                "400 Bad Request",
                message.headers.get("Call-ID") or "0",
                message.headers.get("From") or "unknown"
            )

            return False

        # Potvrda promjene stanja
        self.send_message(
            conn,
            "200 OK",
            self.call_id,
            self.peer
        )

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

        expected, target_state, pending = self.TRANSITIONS[command]

        with self.lock:

            if self.state != expected:

                print("Komanda nije dozvoljena u trenutnom stanju.")
                return False

            call_id = self.call_id
            peer = self.peer

            self.state = pending

        try:

            # Pronalazenje adrese drugog korisnika
            address = self.lookup_address(peer)

            if address is None:
                return False

            # Uspostavljanje TCP konekcije
            with socket.socket(
                socket.AF_INET,
                socket.SOCK_STREAM
            ) as sock:

                sock.settimeout(5)
                sock.connect(address)

                # Slanje HOLD ili RESUME poruke
                self.send_message(
                    sock, command, call_id, peer
                )

                # Prijem odgovora
                response = self.receive_message(sock)

            with self.lock:

                # Druga strana je u medjuvremenu
                # mogla zavrsiti poziv
                if (
                    self.call_id != call_id
                    or self.state != pending
                ):
                    return False

                valid = (
                    response.command == "200 OK"
                    and response.headers.get("Call-ID") == call_id
                    and response.headers.get("From") == peer
                    and response.headers.get("To") == self.username
                )

                if valid:
                    self.state = target_state

            if valid:

                print(f"Stanje: {self.STATE_NAMES[target_state]}")
                return True

            print("Promjena stanja nije potvrdjena.")
            return False

        except (OSError, ValueError) as error:

            print(f"Greska pri promjeni stanja: {error}")
            return False

        finally:

            # Povratak u prethodno stanje ako
            # promjena nije uspjesno izvrsena
            with self.lock:

                if (
                    self.call_id == call_id
                    and self.state == pending
                ):
                    self.state = expected