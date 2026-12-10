class SIPMessage:

    def __init__(self, command, headers=None, body=""):
        self.command = command
        self.headers = headers if headers is not None else {}
        self.body = body

    # Pretvaranje objekta u tekstualnu poruku
    def serialize(self):

        message = self.command + "\n"

        for key, value in self.headers.items():
            message += f"{key}: {value}\n"

        message += "\n"
        message += self.body

        return message 

    # Pretvaranje tekstualne poruke u objekat
    @classmethod
    def parse(cls, data):

        header_part, separator, body = data.partition("\n\n")

        lines = header_part.splitlines()

        command = lines[0].strip() if lines else ""

        headers = {}

        for line in lines[1:]:
            if ":" in line:
                key, value = line.split(":", 1)
                headers[key.strip()] = value.strip()

        return cls(command, headers, body)

    