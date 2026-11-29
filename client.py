import socket

REGISTRAR_IP = "127.0.0.1"
REGISTRAR_PORT = 5060

def send_to_registrar(message):
    """Pomoćna funkcija za slanje poruke registraru i prijem odgovora"""
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.connect((REGISTRAR_IP, REGISTRAR_PORT))
    sock.sendall(message.encode("utf-8"))
    response = sock.recv(1024).decode("utf-8")
    sock.close()
    return response

def register_user(username, listening_port):
    msg = (
        "REGISTER\n"
        "Call-ID: 100\n"
        "Seq: 1\n"
        f"From: {username}\n"
        "To: registrar\n"
        f"Reply-To: 127.0.0.1:{listening_port}\n\n"
    )
    print(f"\n---> [TEST] Registrujem korisnika: {username}")
    res = send_to_registrar(msg)
    print(f"<--- [ODGOVOR SERVERA]:\n{res.strip()}")

def lookup_user(from_user, target_user):
    msg = (
        "LOOKUP\n"
        "Call-ID: 200\n"
        "Seq: 1\n"
        f"From: {from_user}\n"
        f"To: {target_user}\n\n"
    )
    print(f"\n---> [TEST] {from_user} traži adresu korisnika: {target_user}")
    res = send_to_registrar(msg)
    print(f"<--- [ODGOVOR SERVERA]:\n{res.strip()}")

if __name__ == "__main__":
    print("===== POKRETANJE 'GOTOVO KADA' SCENARIJA =====\n")

    # 1. Registracija prvog klijenta (alice)
    register_user(username="Lucia", listening_port=5061)

    # 2. Registracija drugog klijenta (bob)
    register_user(username="Jason", listening_port=5062)

    # 3. Pokušaj pronalaska postojećeg korisnika (alice traži boba)
    lookup_user(from_user="Lucia", target_user="Jason")

    # 4. Pokušaj pronalaska NEPOZNATOG korisnika (alice traži charlieja koji ne postoji)
    lookup_user(from_user="Jason", target_user="Mandy")