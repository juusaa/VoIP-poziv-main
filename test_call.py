import socket
import threading

from call_ringing import initiate_call
from call_ringing import listen_for_calls

username = input("Unesite korisnicko ime: ")
port = int(input("Unesite port: "))

server_sock = socket.socket(
    socket.AF_INET, socket.SOCK_STREAM
)

server_sock.setsockopt(
    socket.SOL_SOCKET, socket.SO_REUSEADDR, 1
)

server_sock.bind(("127.0.0.1", port))
server_sock.listen(5)

listener = threading.Thread(
    target=listen_for_calls,
    args=(server_sock, username),
    daemon=True
)

listener.start()

while True:
    command = input("\nUnesite call ili exit: ")

    if command == "call":
        target = input("Koga zelite pozvati: ")
        target_port = int(input("Port korisnika: "))

        initiate_call(
            username,
            target,
            ("127.0.0.1", target_port)
        )

    elif command == "exit":
        break

server_sock.close()