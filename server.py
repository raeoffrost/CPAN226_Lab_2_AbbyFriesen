# This program was modified by Abby Friesen / n01719981
import socket
import argparse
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


def run_server(port, output_file):
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.bind(("", port))

    print(f"[*] Server listening on port {port}")
    print(f"[*] Writing received data to: {output_file}")

    expected_seq = 0
    buffer = {}       # seq -> payload
    fin_seq = None    # number of DATA packets expected (next seq after last DATA)

    try:
        with open(output_file, "wb") as f:
            while True:
                pkt, addr = sock.recvfrom(65535)

                try:
                    pkt_type, seq, payload = unpack_packet(pkt)
                except Exception:
                    continue

                if pkt_type == TYPE_DATA:
                    # Always ACK the DATA seq, even if duplicate/out-of-order
                    sock.sendto(pack_packet(TYPE_ACK, seq), addr)

                    if seq < expected_seq:
                        # already wrote it
                        continue

                    if seq == expected_seq:
                        f.write(payload)
                        expected_seq += 1

                        # flush buffered consecutive packets
                        while expected_seq in buffer:
                            f.write(buffer.pop(expected_seq))
                            expected_seq += 1
                    else:
                        # out of order, store for later
                        if seq not in buffer:
                            buffer[seq] = payload

                elif pkt_type == TYPE_FIN:
                    # ACK the FIN (seq field)
                    sock.sendto(pack_packet(TYPE_ACK, seq), addr)

                    # FIN payload carries fin_seq (4 bytes)
                    if len(payload) >= 4:
                        fin_seq = struct.unpack("!I", payload[:4])[0]
                    else:
                        fin_seq = seq

                    # Only stop once we have written everything up to fin_seq
                    if expected_seq >= fin_seq:
                        break
                    # else: keep receiving until we reach fin_seq

                # ignore unknown types

    except KeyboardInterrupt:
        print("\n[!] Server stopped manually.")
    except Exception as e:
        print(f"[!] Error: {e}")
    finally:
        sock.close()
        print("[*] Server socket closed.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Reliable UDP File Receiver (Stop-and-Wait + reorder buffer)")
    parser.add_argument("--port", type=int, default=12001, help="Port to listen on")
    parser.add_argument("--output", type=str, default="received_file.jpg", help="File path to save data")
    args = parser.parse_args()

    run_server(args.port, args.output)