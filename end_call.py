import socket

from client import send_to_registrar
from call_ringing import parse_message, receive_message

#Pronalazenje adrese drugog korisnika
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

#Kreiranje poruke za zavrsetak poziva
def create_bye(username, target, call_id):

    message = (
        "BYE\n"
        f"Call-ID: {call_id}\n"
        "Seq: 1\n"
        f"From: {username}\n"
        f"To: {target}\n\n"
    )

    return message


#Zavrsetak uspostavljenog poziva
def end_call(manager):

    #Provjera stanja poziva
    with manager.lock:
        if manager.state != "ACTIVE":
            print("Nema aktivnog poziva.")
            return

        username = manager.username
        target = manager.peer
        call_id =manager.call_id

    #Pronalazenje adrese drugog korisnika
    address = lookup_address(username, target)

    if address is None:
        return

    #Kreiranje BYE poruke
    message = create_bye(username, target, call_id)

    try:
        #Usostavljanje TCP konekcije
        with socket.socket(socket.AF_INET,
                           socket.SOCK_STREAM) as sock:
            sock.settimeout(5)
            sock.connect(address)

            #Slanje BYE poruke
            sock.sendall(message.encode("utf-8"))
            print(f"\n---> [POSLANA PORUKA]:\n{message.strip()}")

            #Prijem odgovora
            response = receive_message(sock)
            print(f"<--- [PRIMLJENI ODGOVOR]:\n{response.strip()}")

            command, headers = parse_message(response)

            #Provjera odgovora
            if (
                command == "200 OK"
                and headers.get("Call-ID") == call_id
                and headers.get("From") == target
                and headers.get("To") == username
            ):
                print("Poziv uspjesno zavrsen.")
                manager.reset()

            else:
                print("Zavrsetak poziva nije potvrdjen.")

    except OSError as e:
        print(f"Greska: {e}")

#Obrada primljene BYE poruk
def handle_bye(manager, conn, headers):

    caller = headers.get("From")
    call_id = headers.get("Call-ID")

    #Provjera podataka o pozivu
    with manager.lock:
        if (
            manager.state != "ACTIVE"
            or manager.call_id != call_id
            or manager.peer != caller
            or headers.get("To") != manager.username
        ):
            print("Neispravan zahtjev za zavrsetak poziva.")
            return

    #Slanje potvrde
    manager.send_message(conn, "200 OK", call_id, caller)

    print(f"\nKorisnik {caller} je zavrsio poziv.")

    #Brisanje podataka o pozivu
    manager.reset()