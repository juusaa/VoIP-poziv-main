import socket

HOST = "127.0.0.1"  # Lokalna adresa (localhost)
PORT = 5060         # Port na kojem registrar sluša

# Baza korisnika u memoriji: username -> adresa (ip:port)
active_users = {}

def parse_message(data_str):
    """Pomoćna funkcija koja razbija tekstualnu poruku na zaglavlja"""
    lines = data_str.strip().split("\n")
    command = lines[0].strip()
    headers = {}
    for line in lines[1:]:
        if ":" in line:
            key, val = line.split(":", 1)
            headers[key.strip()] = val.strip()
    return command, headers

def start_registrar():
    server_sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    # Omogućava brzo ponovno pokretanje porta bez čekanja
    server_sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    server_sock.bind((HOST, PORT))
    server_sock.listen(5)
    print(f"[REGISTRAR] Pokrenut na {HOST}:{PORT}, čeka poruke...")

    while True:
        conn, addr = server_sock.accept()
        data = conn.recv(1024).decode("utf-8")
        if not data:
            conn.close()
            continue

        command, headers = parse_message(data)

        # registracija
        if command == "REGISTER":
            user = headers.get("From")
            reply_to = headers.get("Reply-To")  # npr. "127.0.0.1:5061"

            # Spasimo korisnika u bazu
            active_users[user] = reply_to
            print(f"[REGISTRAR] Registrovan korisnik: {user} sa adrese {reply_to}")
            print(f"[REGISTRAR] Trenutno aktivni: {active_users}")

            # Odgovor klijentu (200 OK)
            response = (
                "200 OK\n"
                f"Call-ID: {headers.get('Call-ID', '0')}\n"
                f"Seq: {headers.get('Seq', '1')}\n"
                f"To: {user}\n\n"
            )
            conn.sendall(response.encode("utf-8"))

        #provjera da li je registrovan    
        elif command == "LOOKUP":
            sender = headers.get("From")
            target_user = headers.get("To")
            call_id = headers.get("Call-ID", "0")
            seq = headers.get("Seq", "1")

            # Provjeravamo da li je traženi korisnik u bazi
            if target_user in active_users:
                target_address = active_users[target_user]
                print(f"[REGISTRAR] {sender} traži {target_user} -> Pronađen na {target_address}")
                response = (
                    "302 Moved Temporarily\n"
                    f"Call-ID: {call_id}\n"
                    f"Seq: {seq}\n"
                    f"Contact: {target_address}\n\n"
                )
            else:
                # Traženi korisnik NIJE u bazi (tačan zahtjev iz tvog opisa!)
                print(f"[REGISTRAR] {sender} traži {target_user} -> Korisnik nije registrovan")
                response = (
                    "404 Not Found\n"
                    f"Call-ID: {call_id}\n"
                    f"Seq: {seq}\n"
                    "Message: Korisnik nije registrovan\n\n"
                )

            conn.sendall(response.encode("utf-8"))

        conn.close()

if __name__ == "__main__":
    start_registrar()