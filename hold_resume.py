class CallStateMachine:
    def __init__(self, call_id, caller, callee):
        self.call_id = call_id
        self.caller = caller
        self.callee = callee
        # Početno stanje pretpostavljamo da je već uspostavljen poziv
        self.state = "Aktivan"
        print(f"[POZIV {self.call_id}] Stanje: {self.state}")

    def handle_signal(self, command):
        """Obrada signalizacijskih poruka i prelazak u nova stanja"""
        command = command.strip().upper()

        if self.state == "Aktivan":
            if command == "HOLD":
                self.state = "Na čekanju"
                print(f"[POZIV {self.call_id}] Signal HOLD primljen/poslan -> Novo stanje: {self.state}")
                return "200 OK\nState: Na čekanju\n\n"
            elif command == "BYE":
                self.state = "Završen"
                print(f"[POZIV {self.call_id}] Poziv završen -> Novo stanje: {self.state}")
                return "200 OK\nState: Završen\n\n"

        elif self.state == "Na čekanju":
            if command == "RESUME":
                self.state = "Aktivan"
                print(f"[POZIV {self.call_id}] Signal RESUME primljen/poslan -> Novo stanje: {self.state}")
                return "200 OK\nState: Aktivan\n\n"
            elif command == "BYE":
                # Kriterij iz zadatka: prekid poziva dok je na čekanju!
                self.state = "Završen"
                print(f"[POZIV {self.call_id}] Prekid poziva dok je bio na čekanju -> Novo stanje: {self.state}")
                return "200 OK\nState: Završen\n\n"

        return "400 Bad Request\nMessage: Nevažeća komanda za trenutno stanje\n\n"

# Veza postojece lokalne logike s mreznim CallManager objektom.
import socket

from call_ringing import parse_message, receive_message
from end_call import lookup_address


STATE_NAMES = {"ACTIVE": "Aktivan", "HELD": "Na čekanju"}
TRANSITIONS = {"HOLD": ("ACTIVE", "HELD"), "RESUME": ("HELD", "ACTIVE")}


def handle_hold_resume(manager, conn, command, headers):
    expected, target_state = TRANSITIONS[command]
    call_id = headers.get("Call-ID")
    sender = headers.get("From")
    with manager.lock:
        if (manager.state != expected or manager.call_id != call_id
                or manager.peer != sender or headers.get("To") != manager.username):
            manager.send_message(conn, "400 Bad Request", call_id or "0", sender or "unknown")
            return
        machine = CallStateMachine(call_id, sender, manager.username)
        machine.state = STATE_NAMES[expected]
        machine.handle_signal(command)
        manager.send_message(conn, "200 OK", call_id, sender)
        manager.state = target_state
        print(f"Stanje: {machine.state}")


def change_hold_state(manager, command):
    expected, target_state = TRANSITIONS[command]
    pending = "HOLD_PENDING" if command == "HOLD" else "RESUME_PENDING"
    with manager.lock:
        if manager.state != expected:
            print("Komanda nije dozvoljena u trenutnom stanju.")
            return
        call_id, peer = manager.call_id, manager.peer
        manager.state = pending
    try:
        address = lookup_address(manager.username, peer)
        if address is None:
            return
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
            sock.settimeout(5)
            sock.connect(address)
            manager.send_message(sock, command, call_id, peer)
            response, headers = parse_message(receive_message(sock))
        with manager.lock:
            # Druga strana je u medjuvremenu mogla zavrsiti poziv.
            if manager.call_id != call_id or manager.state != pending:
                return
            if (response == "200 OK" and headers.get("Call-ID") == call_id
                    and headers.get("From") == peer
                    and headers.get("To") == manager.username):
                manager.state = target_state
                print(f"Stanje: {STATE_NAMES[target_state]}")
            else:
                print("Promjena stanja nije potvrdjena.")
    except OSError as error:
        print(f"Greska pri promjeni stanja: {error}")
    finally:
        with manager.lock:
            if manager.call_id == call_id and manager.state == pending:
                manager.state = expected
