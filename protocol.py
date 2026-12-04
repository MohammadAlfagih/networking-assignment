import json

BUFFER_SIZE = 64 * 1024
PORT = 5000

def send_json(sock, message):
    sock.sendall(
        json.dumps(message).encode("utf-8") + b"\n" 
        # since tcp dont knwo where the message ends
        # we add \n to every message as indictor of message has end
    )

def receive_json(reader):
    line = reader.readline()

    if not line:
        raise EOFError("connection close") # error because we expect \n
    if not line.endswith(b"\n"):
        raise EOFError("incomplte json")

    message = json.loads(line)

    if not isinstance(message,dict):
        raise ValueError("expected json")
    return message

def send_file(sock,file,size):
    # our protocol needs the size of the message to ensure the reciver can handle
    remaining = size

    while remaining:
        #we dont want to send file bigger than BUFFER_size in one shot
        #because it will be tough for the ram, expect sending 5gb file in one shot
        chunk = file.read(min(BUFFER_SIZE, remaining))
        
        if not chunk:
            raise EOFError("Source file ended unexpctedly")
        sock.sendall(chunk)
        remaining -= len(chunk) #

def receive_file(reader,file,size):
    # same buffer logic here, since we have the size as parmeter we can recive the file in more then one shot
    remaining = size
    while remaining:
        chunk = reader.read(min(BUFFER_SIZE,remaining))
        if not chunk:
            raise EOFError("file transfere not complete")
        file.write(chunk)
        remaining -= len(chunk)

def valid_filename(name):
    # we need to chack the file name, because we dont want the client to get access to folders he should not 
    return (isinstance(name, str) and bool(name)
            and name not in ('.', '..') and not name.startswith('.upload-')
            and not any(c in name for c in '/\\:\x00<>"|?*')
            and not name.endswith((' ', '.'))
            and all(ord(c) >= 32 for c in name))


def valid_size(size):
    return type(size) is int and size >= 0