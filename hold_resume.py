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