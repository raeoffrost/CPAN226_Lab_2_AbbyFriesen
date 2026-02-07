# This program was modified by Abby Friesen / n01719981
import socket
import argparse
import time
import os
import struct

# Packet format:
# type (1 byte) | seq (4 bytes) | length (2 bytes) | payload (length bytes)
# type: 0=DATA, 1=ACK, 2=FIN
HDR_FMT = "!BIH"
HDR_SIZE = struct.calcsize(HDR_FMT)

TYPE_DATA = 0
TYPE_ACK  = 1
TYPE_FIN  = 2


def pack_packet(pkt_type: int, seq: int, payload: bytes = b"") -> bytes:
    payload = payload or b""
    if len(payload) > 65535:
        raise ValueError("Payload too large")
    return struct.pack(HDR_FMT, pkt_type, seq, len(payload)) + payload


def unpack_packet(data: bytes):
    if len(data) < HDR_SIZE:
        raise ValueError("Packet too short")
    pkt_type, seq, length = struct.unpack(HDR_FMT, data[:HDR_SIZE])
    payload = data[HDR_SIZE:HDR_SIZE + length]
    return pkt_type, seq, payload


def wait_for_ack(sock: socket.socket, want_seq: int) -> bool:
    # Return True if ACK(want_seq) received before timeout; else False.
    while True:
        try:
            pkt, _ = sock.recvfrom(65535)
        except socket.timeout:
            return False

        try:
            pkt_type, seq, _ = unpack_packet(pkt)
        except Exception:
            continue

        if pkt_type == TYPE_ACK and seq == want_seq:
            return True
        # ignore unrelated packets


def run_client(target_ip, target_port, input_file, chunk_size=4096, timeout=0.25, max_retries=80):
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.settimeout(timeout)
    server_address = (target_ip, target_port)

    print(f"[*] Sending file '{input_file}' to {target_ip}:{target_port}")

    if not os.path.exists(input_file):
        print(f"[!] Error: File '{input_file}' not found.")
        return

    seq = 0

    try:
        with open(input_file, "rb") as f:
            while True:
                chunk = f.read(chunk_size)
                if not chunk:
                    # End of file reached
                    break

                # Send the chunk

                pkt = pack_packet(TYPE_DATA, seq, chunk)

                retries = 0
                while True:
                    sock.sendto(pkt, server_address)
                    ok = wait_for_ack(sock, seq)
                    if ok:
                        break
                    retries += 1
                    if retries > max_retries:
                        raise TimeoutError(f"Too many timeouts waiting for ACK {seq}")

                seq += 1

        # FIN tells server how many DATA packets to expect (fin_seq = next seq number)
        fin_payload = struct.pack("!I", seq)
        fin_pkt = pack_packet(TYPE_FIN, seq, fin_payload)

        retries = 0
        while True:
            sock.sendto(fin_pkt, server_address)
            ok = wait_for_ack(sock, seq)  # FIN uses seq field too
            if ok:
                break
            retries += 1
            if retries > max_retries:
                raise TimeoutError("Too many timeouts waiting for FIN ACK")

        print("[*] File transmission complete.")

    except Exception as e:
        print(f"[!] Error: {e}")
    finally:
        sock.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Reliable UDP File Sender (Stop-and-Wait)")
    parser.add_argument("--target_ip", type=str, default="127.0.0.1", help="Destination IP (Relay or Server)")
    parser.add_argument("--target_port", type=int, default=12000, help="Destination Port")
    parser.add_argument("--file", type=str, required=True, help="Path to file to send")
    parser.add_argument("--chunk", type=int, default=4096, help="Chunk size (bytes)")
    parser.add_argument("--timeout", type=float, default=0.25, help="ACK timeout seconds")
    args = parser.parse_args()

    run_client(args.target_ip, args.target_port, args.file, chunk_size=args.chunk, timeout=args.timeout)