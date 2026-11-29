import socket
import threading

from client import register_user
from accept_reject import CallManager
from end_call import lookup_address, end_call
from hold_resume import change_hold_state

# Registracija korisnika
username = input("Unesite korisnicko ime: ")

server_sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
server_sock.bind(("127.0.0.1", 0))
port = server_sock.getsockname()[1]
server_sock.listen(5)

register_user(username, port)

manager = CallManager(username)

# Osluskivanje dolaznih poruka
threading.Thread(target=manager.listen, args=(server_sock,), daemon=True).start()

print("\nDostupne komande: call, accept, reject, end, hold, resume, status, exit")

# Izvrsavanje komandi
while True:
    command = input("\n> ").strip()

    if command == "call":
        target = input("Koga zelite pozvati: ")

        if target == username:
            print("Ne mozete pozvati sami sebe.")
            continue

        address = lookup_address(username, target)

        if address is not None:
            threading.Thread(target=manager.make_call, args=(target, address), daemon=True).start()

    elif command == "accept":
        manager.accept_call()

    elif command == "reject":
        manager.reject_call()

    elif command == "end":
        end_call(manager)

    elif command in ("hold", "resume"):
        change_hold_state(manager, command.upper())

    elif command == "status":
        print(f"Trenutno stanje: {manager.state}")

    elif command == "exit":
        break

    else:
        print("Nepoznata komanda.")

server_sock.close()