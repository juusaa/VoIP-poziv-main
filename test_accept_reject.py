import socket
import threading

from client import register_user, send_to_registrar
from call_ringing import parse_message
from accept_reject import CallManager


# Pronalazenje korisnika
def lookup_address(username, target):

    message = (
        "LOOKUP\n"
        "Call-ID: 200\n"
        "Seq: 1\n"
        f"From: {username}\n"
        f"To: {target}\n\n"
    )

    response = send_to_registrar(message)

    command, headers = parse_message(response)

    if command == "302 Moved Temporarily":

        ip, port = headers["Contact"].rsplit(":", 1)

        return ip, int(port)

    print("Korisnik nije registrovan.")
    return None


# Unos korisnickog imena
username = input("Unesite korisnicko ime: ")

# Kreiranje socketa
server_sock = socket.socket(
    socket.AF_INET,
    socket.SOCK_STREAM
)

server_sock.bind(("127.0.0.1", 0))

port = server_sock.getsockname()[1]

server_sock.listen(5)

# Registracija korisnika
register_user(username, port)

# Upravljanje pozivima
manager = CallManager(username)

# Pokretanje niti za dolazne pozive
threading.Thread(
    target=manager.listen,
    args=(server_sock,),
    daemon=True
).start()


print("\nDostupne komande:")
print("call - Upucivanje poziva")
print("accept - Prihvatanje poziva")
print("reject - Odbijanje poziva")
print("status - Prikaz stanja")
print("exit - Izlaz")


while True:

    command = input("\n> ").strip()

    if command == "call":

        target = input("Koga zelite pozvati: ")

        if target == username:
            print("Ne mozete pozvati sami sebe.")
            continue

        address = lookup_address(username, target)

        if address is not None:

            threading.Thread(
                target=manager.make_call,
                args=(target, address),
                daemon=True
            ).start()

    elif command == "accept":

        manager.accept_call()

    elif command == "reject":

        manager.reject_call()

    elif command == "status":

        print(f"Trenutno stanje: {manager.state}")

    elif command == "exit":

        break

    else:

        print("Nepoznata komanda.")


server_sock.close()