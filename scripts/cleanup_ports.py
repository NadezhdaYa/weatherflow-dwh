#!/usr/bin/env python3
"""
Utility to clean up occupied ports
"""

import socket
import subprocess
import sys


def kill_process_on_port(port):
    """Kill process occupying the specified port"""
    try:
        if sys.platform == "win32":
            # Windows
            result = subprocess.run(
                ["netstat", "-ano", "|", "findstr", f":{port}"],
                capture_output=True, text=True, shell=True
            )
            if result.returncode == 0:
                for line in result.stdout.split('\n'):
                    if f":{port}" in line:
                        parts = line.split()
                        if len(parts) > 4:
                            pid = parts[4]
                            subprocess.run(["taskkill", "/PID", pid, "/F"], capture_output=True)
                            print(f"✅ Killed process {pid} on port {port}")
        else:
            # Linux/Mac
            result = subprocess.run(
                ["lsof", "-ti", f":{port}"],
                capture_output=True, text=True
            )
            if result.returncode == 0:
                pids = result.stdout.strip().split('\n')
                for pid in pids:
                    if pid:
                        subprocess.run(["kill", "-9", pid], capture_output=True)
                        print(f"✅ Killed process {pid} on port {port}")
    except Exception as e:
        print(f"❌ Error cleaning port {port}: {e}")


def main():
    ports = [8050, 8051, 8052, 8053, 8054]
    print("🧹 Cleaning up occupied ports...")

    for port in ports:
        kill_process_on_port(port)

    print("✅ Port cleanup completed")


if __name__ == "__main__":
    main()