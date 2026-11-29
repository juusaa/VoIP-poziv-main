import socket
import uuid

# Evidencija poziva i njihovih stanja
calls = {}


# Parsiranje signalizacijske poruke
def parse_message(data_str):
    lines = data_str.strip().split("\n")
    command = lines[0].strip()
    headers = {}

    for line in lines[1:]:
        if ":" in line:
            key, val = line.split(":", 1)
            headers[key.strip()] = val.strip()

    return command, headers


# Prijem kompletne TCP poruke
def receive_message(sock):
    data = b""

    while b"\n\n" not in data:
        chunk = sock.recv(1024)

        if not chunk:
            break

        data += chunk

    return data.decode("utf-8")


# Upucivanje poziva
def initiate_call(username, target_user, target_address):

    # Generisanje jedinstvenog identifikatora poziva
    call_id = str(uuid.uuid4())

    # Kreiranje INVITE poruke
    message = (
        "INVITE\n"
        f"Call-ID: {call_id}\n"
        "Seq: 1\n"
        f"From: {username}\n"
        f"To: {target_user}\n\n"
    )

    # Evidentiranje poziva
    calls[call_id] = {
        "user": target_user,
        "state": "CALLING"
    }

    try:
        with socket.socket(socket.AF_INET,
                           socket.SOCK_STREAM) as sock:

            sock.settimeout(5)
            sock.connect(target_address)

            sock.sendall(message.encode("utf-8"))

            print(f"Pozivanje korisnika {target_user}...")

            # Prijem odgovora drugog klijenta
            response = receive_message(sock)
            command, headers = parse_message(response)

            if (
                command == "180 Ringing"
                and headers.get("Call-ID") == call_id
                and headers.get("From") == target_user
                and headers.get("To") == username
            ):
                calls[call_id]["state"] = "RINGING"

                print(f"Korisnik {target_user}: Zvoni...")
                print(f"Call-ID: {call_id}")

            else:
                calls[call_id]["state"] = "FAILED"
                print("Neocekivan odgovor.")

    except OSError as e:
        calls[call_id]["state"] = "FAILED"
        print(f"Greska pri uspostavljanju poziva: {e}")

    return call_id


# Obrada dolaznog poziva
def handle_invite(conn, username, headers):

    caller = headers.get("From")
    call_id = headers.get("Call-ID")
    seq = headers.get("Seq", "1")

    if not caller or not call_id:
        return

    if headers.get("To") != username:
        return

    # Evidentiranje dolaznog poziva
    calls[call_id] = {
        "user": caller,
        "state": "RINGING"
    }

    print(f"\nDolazni poziv od: {caller}")
    print(f"Call-ID: {call_id}")

    # Kreiranje odgovora 180 Ringing
    response = (
        "180 Ringing\n"
        f"Call-ID: {call_id}\n"
        f"Seq: {seq}\n"
        f"From: {username}\n"
        f"To: {caller}\n\n"
    )

    conn.sendall(response.encode("utf-8"))


# Osluskivanje dolaznih poziva
def listen_for_calls(server_sock, username):

    print("Cekanje dolaznih poziva...")

    while True:
        conn, addr = server_sock.accept()

        with conn:
            try:
                conn.settimeout(5)

                data = receive_message(conn)

                if not data:
                    continue

                command, headers = parse_message(data)

                if command == "INVITE":
                    handle_invite(conn, username, headers)

            except OSError as e:
                print(f"Greska pri prijemu poziva: {e}")