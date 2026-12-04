import os
import socket
import tempfile
import time
from pathlib import Path
from protocol import (PORT, send_json, receive_json, send_file,
                      receive_file, valid_filename, valid_size)



DOWNLOAD_DIR = Path(__file__).resolve().parent / 'downloads'
def show_help():
    print('''\nAvailable commands:
  HELP                 Show commands
  LIST                 List files on server
  UPLOAD <path>        Upload a local file
  DOWNLOAD <filename>  Download a shared file
  QUIT                 Close connection\n''')


def list_files(sock, reader):
    send_json(sock, {'command': 'LIST'})
    response = receive_json(reader)
    if response['status'] != 'OK':
        print('ERROR:', response['message'])
        return
    files = response['files']
    print('\nShared files:')
    for name in files:
        print(' -', name)
    if not files:
        print(' (empty)')


def upload(sock, reader, argument, start):
    path = Path(argument).expanduser()
    if not path.is_file():
        print('ERROR: Local file not found')
        return
    if not valid_filename(path.name):
        print('ERROR: Invalid filename')
        return
    try:
        file = path.open('rb')
    except OSError as exc:
        print('ERROR:', exc)
        return
    with file:
        size = os.fstat(file.fileno()).st_size
        send_json(sock, {'command': 'UPLOAD', 'filename': path.name, 'size': size})
        response = receive_json(reader)
        if response['status'] != 'READY':
            print('ERROR:', response['message'])
            return
        send_file(sock, file, size)
        response = receive_json(reader)
        end = time.perf_counter()  # Complete confirmation received.
    if response['status'] == 'OK':
        print(f'Uploaded: {path.name} ({size} bytes) | SUCCESS')
        print(f'Upload time: {end - start:.6f} seconds')
    else:
        print('ERROR:', response['message'])


def download(sock, reader, name, start):
    if not valid_filename(name):
        print('ERROR: Invalid filename')
        return
    send_json(sock, {'command': 'DOWNLOAD', 'filename': name})
    response = receive_json(reader)
    if response['status'] != 'OK':
        print('ERROR:', response['message'])
        return
    size = response['size']
    if response['filename'] != name or not valid_size(size):
        raise ValueError('Invalid download metadata')

    temp_path = None
    try:
        # A partial download must never appear as a completed file.
        with tempfile.NamedTemporaryFile(mode='wb', dir=DOWNLOAD_DIR,
                                         prefix='.upload-', delete=False) as file:
            temp_path = Path(file.name)
            receive_file(reader, file, size)
        destination = DOWNLOAD_DIR / name
        os.replace(temp_path, destination)
        end = time.perf_counter()  # File fully received, closed and renamed.
    finally:
        if temp_path is not None:
            temp_path.unlink(missing_ok=True)
    print(f'Downloaded: {name} ({size} bytes) | SUCCESS')
    print(f'Download time: {end - start:.6f} seconds')
    print(f'Saved to: {destination}')


def main():
    DOWNLOAD_DIR.mkdir(exist_ok=True)
    host = input('Server IP: ').strip()
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
            # Connect just once. All requests reuse this TCP connection.
            sock.connect((host, PORT))
            print(f'Connected to {host}:{PORT}')
            with sock.makefile('rb') as reader:
                show_help()
                while True:
                    line = input('> ').strip()
                    start = time.perf_counter()
                    if not line:
                        continue
                    parts = line.split(maxsplit=1)
                    command = parts[0].upper()
                    argument = parts[1].strip().strip('"') if len(parts) == 2 else ''
                    if command == 'HELP' and not argument:
                        show_help()
                    elif command == 'LIST' and not argument:
                        list_files(sock, reader)
                    elif command == 'UPLOAD' and argument:
                        upload(sock, reader, argument, start)
                    elif command == 'DOWNLOAD' and argument:
                        download(sock, reader, argument, start)
                    elif command == 'QUIT' and not argument:
                        send_json(sock, {'command': 'QUIT'})
                        print(receive_json(reader)['message'])
                        break
                    else:
                        print('ERROR: Invalid command. Type HELP.')
    except (OSError, EOFError, ValueError) as exc:
        print('Connection or transfer error:', exc)
    except KeyboardInterrupt:
        print('\nClient interrupted')
    finally:
        print('Disconnected')


if __name__ == '__main__':
    main()
