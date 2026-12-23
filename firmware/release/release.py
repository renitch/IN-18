"""Publish a firmware build: copies the .bin next to this script and writes the signed latest.json.

    python firmware/release/release.py --key ota_private.pem [--bin firmware/IN18Clock/build/IN18Clock.ino.bin] [--notes "..."]

The key is an ECDSA P-256 private key (openssl ecparam -name prime256v1 -genkey -noout -out ota_private.pem). Its public
half is OTA_PUBKEY in config.h. Never put the private key into the repository. Needs the openssl command.
"""
import argparse, base64, hashlib, json, os, re, subprocess

HERE = os.path.dirname(os.path.abspath(__file__))
ap = argparse.ArgumentParser()
ap.add_argument("--key", required=True)
ap.add_argument("--bin", default=os.path.join(HERE, "..", "IN18Clock", "build", "IN18Clock.ino.bin"))
ap.add_argument("--out", default=HERE)
ap.add_argument("--notes", default="")
a = ap.parse_args()

data = open(a.bin, "rb").read()
version = re.search(rb"IN18CLOCK-FW:(\d[\w.-]*)\|", data).group(1).decode()
sha = hashlib.sha256(data).hexdigest()
message = "IN18CLOCK-FW:%s|%d|%s" % (version, len(data), sha)
sig = subprocess.run(["openssl", "dgst", "-sha256", "-sign", a.key], input=message.encode(), capture_output=True, check=True).stdout
pub = subprocess.run(["openssl", "ec", "-in", a.key, "-pubout", "-outform", "DER"], capture_output=True, check=True).stdout
if base64.b64encode(pub) not in data:
    raise SystemExit("The firmware was built with another OTA_PUBKEY: clocks with it would refuse the next release.")
open(os.path.join(a.out, "IN18Clock.bin"), "wb").write(data)
with open(os.path.join(a.out, "latest.json"), "w", newline="\n") as f:
    json.dump({"version": version, "file": "IN18Clock.bin", "size": len(data), "sha256": sha,
               "sig": base64.b64encode(sig).decode(), "notes": a.notes}, f, indent=1)
    f.write("\n")
print("released", version, len(data), "bytes")
