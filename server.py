import os
import socket
import tempfile
import threading # we need so each clinet runs concurently
from pathlib import Path
from protocol import(PORT,send_file,send_json,receive_file,receive_json,valid_filename,valid_size)

HOST = "0.0.0.0"
SHARED_DIR = Path(__file__).resolve().parent / 'shared'
UPLOAD_LOCK = threading.Lock() # used so the all clints can read at the same time but one only uploads
PENDING = set()

def error(conn,message):
    send_json(conn,{"status":"ERROR","message":message})


def list_files(conn):
    files = sorted(p.name for p in SHARED_DIR.iterdir() if p.is_file() and valid_filename(p.name))
    send_json(conn,{"status":"OK","files": files})


def upload(conn , reader, request):
    name,size = request.get("filename") , request.get("size")
    if not valid_filename(name) or not valid_size(size):
        return error(conn,"invalid filename or size")

    dest = SHARED_DIR /name #resevre file name
    key = name.casefold()

    with UPLOAD_LOCK:
        duplicate = (key in PENDING or dest.exists() or any(p.name.casefold() == key for p in SHARED_DIR.iterdir()))
        if not duplicate:
            PENDING.add(key)
    if duplicate: 
        return error(conn,"File already exists")

    
    temp_path = None


    try:
        try:
            file = tempfile.NamedTemporaryFile(mode="wb",dir=SHARED_DIR,prefix=".upload-",delete=False)
        except OSError:
            return error(conn,"cant create server file")

        temp_path = Path(file.name)
        with file:
            send_json(conn,{'status': 'READY'})
            receive_file(reader,file,size)
        # Publish the file only after all bytes have been written and closed.
        # The same directory keeps the rename on the same filesystem.
        try:
            with UPLOAD_LOCK:
                if dest.exists():
                    return error(conn, 'File already exists')
                os.replace(temp_path, dest)
        except OSError:
            return error(conn, 'Cannot save file')
        send_json(conn, {'status': 'OK', 'message': 'File uploaded successfully'})
        print(f'Uploaded: {name} ({size} bytes)', flush=True)
    finally:
        try:
            if temp_path is not None:
                temp_path.unlink(missing_ok=True)
        finally:
            with UPLOAD_LOCK:
                PENDING.discard(key)

def download(conn, request):
    name = request.get('filename')

    if not valid_filename(name):
        return error(conn, 'Invalid filename')

    
    path = SHARED_DIR / name
    
    try:
        file = path.open('rb')
    except FileNotFoundError:
        return error(conn, 'File not found')

    
    except OSError:
        return error(conn, 'Cannot open file')

    with file:
        size = os.fstat(file.fileno()).st_size
        send_json(conn, {'status': 'OK', 'filename': name, 'size': size})
        send_file(conn, file, size)
    print(f'Sent: {name} ({size} bytes)', flush=True)


def handle_client(conn, address):
    print(f'Connected: {address}', flush=True)
    try:
        with conn, conn.makefile('rb') as reader:
            while True:
                try:
                    request = receive_json(reader)
                except ValueError:
                    error(conn, 'Invalid JSON request')
                    continue
                command = request.get('command')
                if command == 'LIST':
                    list_files(conn)
                elif command == 'UPLOAD':
                    upload(conn, reader, request)
                elif command == 'DOWNLOAD':
                    download(conn, request)
                elif command == 'QUIT':
                    send_json(conn, {'status': 'OK', 'message': 'Goodbye'})
                    break
                else:
                    error(conn, 'Unknown command')
    except (EOFError, OSError) as exc:
        # If a binary transfer is interrupted, its stream cannot be reused.
        print(f'Connection ended: {address}: {exc}', flush=True)
    finally:
        print(f'Disconnected: {address}', flush=True)


def main():
    SHARED_DIR.mkdir(exist_ok=True)
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as server: # creates socket AF_INET = ipv4, SOCK_STREAM = TCP

        server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        server.bind((HOST, PORT)) 
        server.listen()


        print(f'Server listening on {HOST}:{PORT}', flush=True)
        print(f'Shared folder: {SHARED_DIR}', flush=True)


        try:
            while True:
                conn, address = server.accept()
                threading.Thread(target=handle_client, args=(conn, address),
                                 daemon=True).start()
        except KeyboardInterrupt:
            print('\nServer stopped')


if __name__ == '__main__':
    main()