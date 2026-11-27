import socket
import threading

from client import register_user, send_to_registrar

from call_ringing import (
    initiate_call,
    listen_for_calls,
    parse_message
)


# Pronalazenje korisnika preko registrara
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

        address = headers["Contact"]
        ip, port = address.rsplit(":", 1)

        return ip, int(port)

    elif command == "404 Not Found":

        print("Korisnik nije registrovan.")
        return None

    else:
        print("Greska pri pronalazenju korisnika.")
        return None


# Unos podataka korisnika
username = input("Unesite korisnicko ime: ")
port = int(input("Unesite port: "))


# Kreiranje socketa za dolazne pozive
server_sock = socket.socket(
    socket.AF_INET, socket.SOCK_STREAM
)

server_sock.setsockopt(
    socket.SOL_SOCKET,
    socket.SO_REUSEADDR,
    1
)

server_sock.bind(("127.0.0.1", port))
server_sock.listen(5)


# Registracija korisnika kod registrara
register_user(username, port)


# Pokretanje niti za dolazne pozive
listener = threading.Thread(
    target=listen_for_calls,
    args=(server_sock, username),
    daemon=True
)

listener.start()


# Unos komandi
while True:

    command = input("\nUnesite call ili exit: ")

    if command == "call":

        target = input("Koga zelite pozvati: ")

        if target == username:
            print("Ne mozete pozvati sami sebe.")
            continue

        # Registrar pronalazi adresu korisnika
        address = lookup_address(username, target)

        if address is not None:

            # Upucivanje poziva
            initiate_call(
                username,
                target,
                address
            )

    elif command == "exit":
        break

    else:
        print("Nepoznata komanda.")


server_sock.close()