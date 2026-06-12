#!/usr/bin/env python3
import argparse
import sys

def patch_sps(input_path, output_path, old_sps_hex, new_sps_hex):
    try:
        old_sps = bytes.fromhex(old_sps_hex)
        new_sps = bytes.fromhex(new_sps_hex)
    except ValueError as e:
        print(f"Error: Invalid hex string provided. Details: {e}")
        sys.exit(1)
        
    chunk_size = 10 * 1024 * 1024  # 10MB chunks to handle large video files efficiently
    print(f"Patching H.264 stream or MP4 container at: {input_path}")
    print(f"Old SPS length: {len(old_sps)} bytes")
    print(f"New SPS length: {len(new_sps)} bytes")
    
    count = 0
    try:
        with open(input_path, 'rb') as infile:
            with open(output_path, 'wb') as outfile:
                buffer = b''
                while True:
                    chunk = infile.read(chunk_size)
                    if not chunk:
                        break
                    buffer += chunk
                    
                    # Ensure buffer is processed safely at chunk boundaries
                    if len(buffer) > len(old_sps):
                        split_idx = len(buffer) - len(old_sps)
                        to_process = buffer[:split_idx]
                        buffer = buffer[split_idx:]
                        
                        count += to_process.count(old_sps)
                        outfile.write(to_process.replace(old_sps, new_sps))
                
                # Process the remainder
                count += buffer.count(old_sps)
                outfile.write(buffer.replace(old_sps, new_sps))
    except Exception as e:
        print(f"Error during file processing: {e}")
        sys.exit(1)
            
    print(f"Successfully applied {count} patch(es).")
    print(f"Saved patched file to: {output_path}")

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Replace SPS/PPS byte sequences in H.264 raw bitstreams or MP4 metadata.")
    parser.add_argument("input", help="Input file path")
    parser.add_argument("output", help="Output file path")
    parser.add_argument("--old-sps", required=True, help="Old SPS hex string to find")
    parser.add_argument("--new-sps", required=True, help="New SPS hex string to replace with")
    
    args = parser.parse_args()
    patch_sps(args.input, args.output, args.old_sps, args.new_sps)
