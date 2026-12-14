import argparse
import getpass
import json
import sys
from dataclasses import asdict
from . import (CheryClient, Config, MacOSKeychainStore, EncryptedFileStore,
               import_validation_session, CommandTicket, CheryError, control_catalog)


def main(argv=None):
    parser = argparse.ArgumentParser(description="Chery NTSP SDK; commands execute only when explicitly invoked")
    parser.add_argument("--config", help="Optional replacement protocol defaults JSON")
    parser.add_argument("--cache-file", help="Portable encrypted cache; passphrase is prompted securely")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("login", help="Prompt for mobile number and password")
    sub.add_parser("sms-send", help="Send one login SMS with a legitimate slider result")
    sub.add_parser("login-sms", help="Prompt for mobile number and received code")
    sub.add_parser("controls", help="List supported NTSP control schemas without logging in")
    sub.add_parser("vehicles", help="List vehicles with masked VIN")
    for name in ("state", "permissions"):
        p = sub.add_parser(name)
        p.add_argument("--vin")
        if name == "state":
            p.add_argument("--include-location", action="store_true")
    p = sub.add_parser("lock", help="Submit ONE lock request to the selected vehicle")
    p.add_argument("--vin")
    p.add_argument("--wait", action="store_true", help="Wait for a matching final execution receipt")
    p.add_argument("--timeout", type=float, default=50)
    p = sub.add_parser("result", help="Query a previous request; never submits a command")
    p.add_argument("--vin", required=True)
    p.add_argument("--seq", required=True)
    sub.add_parser("clear-cache")
    p = sub.add_parser("import-validation-cache", help="Migrate the existing local validation Keychain entry")
    p.add_argument("directory")
    args = parser.parse_args(argv)
    try:
        if args.command == "controls":
            print(json.dumps(control_catalog(), ensure_ascii=False, indent=2))
            return 0
        if args.cache_file:
            store = EncryptedFileStore(args.cache_file, getpass.getpass("Cache passphrase: "))
        elif sys.platform == "darwin":
            store = MacOSKeychainStore()
        else:
            parser.error("Use --cache-file on this platform")
        if args.command == "import-validation-cache":
            import_validation_session(args.directory, store)
            print('{"imported":true}')
            return 0
        with CheryClient(config=Config.from_file(args.config) if args.config else None, store=store) as client:
            if args.command == "clear-cache":
                client.clear_session()
                print('{"cleared":true}')
                return 0
            if args.command == "login":
                client.login(input("Mobile number: ").strip(), getpass.getpass("Password: "))
                print('{"logged_in":true,"cached":true}')
                return 0
            if args.command == "sms-send":
                phone = input("Mobile number: ").strip()
                proof = getpass.getpass("Slider result JSON (empty for null): ")
                client.send_sms_code(phone, slide_verify_param=json.loads(proof) if proof else None)
                print('{"request_accepted":true}')
                return 0
            if args.command == "login-sms":
                client.login_sms(input("Mobile number: ").strip(), getpass.getpass("SMS code: "))
                print('{"logged_in":true,"cached":true}')
                return 0
            if not client.restore():
                parser.error("No saved session; run login or import-validation-cache first")
            if args.command == "vehicles":
                result = [{"vin_suffix": str(c.get("vin", ""))[-4:], "platform": c.get("platform"),
                           "name": c.get("vehicleName"), "support_control": c.get("supportControl")} for c in client.vehicles()]
            elif args.command == "state":
                state = client.state(args.vin)
                result = {"summary": state.summary(), "raw": state.to_dict(args.include_location)}
            elif args.command == "permissions":
                result = client.permissions(args.vin)
            elif args.command == "lock":
                ticket = client.lock(args.vin)
                # seq is emitted so a later process can query an uncertain/pending command.
                result = {**ticket.to_dict(), "seq": ticket.seq}
                if args.wait:
                    result["execution"] = asdict(client.wait_for_command(ticket, timeout=args.timeout))
            else:
                result = asdict(client.command_result(CommandTicket(args.vin, args.seq, "existing-command")))
            print(json.dumps(result, ensure_ascii=False, indent=2))
            return 0
    except CheryError as error:
        result = {"error": type(error).__name__, "message": str(error)}
        if hasattr(error, "ticket"):
            result["seq"] = error.ticket.seq
            result["vin_suffix"] = error.ticket.vin[-4:]
        print(json.dumps(result, ensure_ascii=False), file=sys.stderr)
        return 2
    except (ValueError, OSError) as error:
        print(json.dumps({"error": type(error).__name__, "message": str(error)}, ensure_ascii=False), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
