import socket
import threading
import uuid

from call_ringing import parse_message, receive_message


class CallManager:

    def __init__(self, username):
        self.username = username
        self.state = "IDLE"
        self.call_id = None
        self.peer = None
        self.decision = None

        self.lock = threading.Lock()
        self.event = threading.Event()

    # Kreiranje signalizacijske poruke
    def create_message(self, command, call_id, target):

        return (
            f"{command}\n"
            f"Call-ID: {call_id}\n"
            "Seq: 1\n"
            f"From: {self.username}\n"
            f"To: {target}\n\n"
        )

    # Slanje poruke
    def send_message(self, conn, command, call_id, target):

        message = self.create_message(
            command, call_id, target
        )

        conn.sendall(message.encode("utf-8"))

    # Povratak u stanje spremnosti
    def reset(self):

        with self.lock:
            self.state = "IDLE"
            self.call_id = None
            self.peer = None
            self.decision = None

        print("Stanje: Spreman")

    # Prihvatanje poziva
    def accept_call(self):

        with self.lock:

            if self.state != "INCOMING":
                print("Nema dolaznog poziva.")
                return

            self.decision = "ACCEPT"
            self.state = "CONNECTING"
            self.event.set()

    # Odbijanje poziva
    def reject_call(self):

        with self.lock:

            if self.state != "INCOMING":
                print("Nema dolaznog poziva.")
                return

            self.decision = "REJECT"
            self.state = "CONNECTING"
            self.event.set()

    # Obrada dolaznog poziva
    def handle_connection(self, conn):

        owns_call = False

        with conn:

            try:
                conn.settimeout(10)

                data = receive_message(conn)
                command, headers = parse_message(data)

                # Obrada zavrsetka poziva
                if command == "BYE":
                    from end_call import handle_bye
                    handle_bye(self, conn, headers)
                    return

                if command != "INVITE":
                    return

                caller = headers.get("From")
                call_id = headers.get("Call-ID")

                if (
                    not caller
                    or not call_id
                    or headers.get("To") != self.username
                ):
                    return

                with self.lock:

                    # Provjera zauzeca
                    if self.state != "IDLE":

                        self.send_message(
                            conn,
                            "486 Busy Here",
                            call_id,
                            caller
                        )

                        print("Novi poziv odbijen: Zauzet")
                        return

                    self.state = "INCOMING"
                    self.call_id = call_id
                    self.peer = caller
                    self.decision = None
                    self.event.clear()
                    owns_call = True

                # Prikaz dolaznog poziva
                print(f"\nDolazni poziv od: {caller}")
                print(f"Call-ID: {call_id}")

                self.send_message(
                    conn,
                    "180 Ringing",
                    call_id,
                    caller
                )

                print("Unesite accept ili reject")

                # Cekanje odluke korisnika
                if not self.event.wait(timeout=60):

                    self.send_message(
                        conn,
                        "603 Decline",
                        call_id,
                        caller
                    )

                    print("Vrijeme za odgovor je isteklo.")
                    self.reset()
                    return

                # Prihvatanje poziva
                if self.decision == "ACCEPT":

                    self.send_message(
                        conn,
                        "200 OK",
                        call_id,
                        caller
                    )

                    response = receive_message(conn)
                    command, headers = parse_message(response)

                    if (
                        command == "ACK"
                        and headers.get("Call-ID") == call_id
                        and headers.get("From") == caller
                        and headers.get("To") == self.username
                    ):

                        with self.lock:
                            self.state = "ACTIVE"

                        print("Poziv prihvacen.")
                        print("Stanje: Aktivan")

                    else:
                        self.reset()

                # Odbijanje poziva
                elif self.decision == "REJECT":

                    self.send_message(
                        conn,
                        "603 Decline",
                        call_id,
                        caller
                    )

                    print("Poziv odbijen.")
                    self.reset()

            except OSError as e:

                print(f"Greska: {e}")

                if owns_call:
                    self.reset()

    # Upucivanje poziva
    def make_call(self, target, address):

        with self.lock:

            if self.state != "IDLE":
                print("Vec imate poziv.")
                return

            call_id = str(uuid.uuid4())

            self.state = "CALLING"
            self.call_id = call_id
            self.peer = target

        try:

            with socket.socket(
                socket.AF_INET,
                socket.SOCK_STREAM
            ) as sock:

                sock.settimeout(70)
                sock.connect(address)

                self.send_message(
                    sock,
                    "INVITE",
                    call_id,
                    target
                )

                print(f"Pozivanje korisnika {target}...")
                print(f"Call-ID: {call_id}")

                # Citanje pojedinacnih TCP poruka
                with sock.makefile(
                    "r", encoding="utf-8"
                ) as stream:

                    while True:

                        lines = []

                        while True:

                            line = stream.readline()

                            if not line:
                                break

                            if line == "\n":
                                break

                            lines.append(line)

                        if not lines:
                            self.reset()
                            return

                        response = "".join(lines)

                        command, headers = parse_message(
                            response
                        )

                        if (
                            headers.get("Call-ID") != call_id
                            or headers.get("From") != target
                            or headers.get("To") != self.username
                        ):
                            self.reset()
                            return

                        if command == "180 Ringing":

                            with self.lock:
                                self.state = "RINGING"

                            print("Stanje: Zvoni")

                        elif command == "200 OK":

                            self.send_message(
                                sock,
                                "ACK",
                                call_id,
                                target
                            )

                            with self.lock:
                                self.state = "ACTIVE"

                            print("Poziv prihvacen.")
                            print("Stanje: Aktivan")
                            return

                        elif command == "603 Decline":

                            print("Korisnik je odbio poziv.")
                            self.reset()
                            return

                        elif command == "486 Busy Here":

                            print("Korisnik je zauzet.")
                            self.reset()
                            return

                        else:
                            self.reset()
                            return

        except OSError as e:

            print(f"Greska pri pozivanju: {e}")
            self.reset()

    # Osluskivanje dolaznih poziva
    def listen(self, server_sock):

        while True:

            try:
                conn, addr = server_sock.accept()

            except OSError:
                break

            threading.Thread(
                target=self.handle_connection,
                args=(conn,),
                daemon=True
            ).start()