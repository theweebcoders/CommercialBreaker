import argparse

def main():
    parser = argparse.ArgumentParser(description="Run different parts of the application.")
    group = parser.add_mutually_exclusive_group()
    group.add_argument('--tom', action='store_true', help="Run the GUI interface (TOM)")
    group.add_argument('--clydes', action='store_true', help="Run the CLI interface")
    group.add_argument('--combreak', action='store_true', help="Run the standalone Commercial Breaker GUI")
    group.add_argument('--webui', action='store_true', help="Run the web interface")
    group.add_argument('--combreakcli', action='store_true', help="Run the CLI interface for the Commercial Breaker")
    parser.add_argument('--docker', action='store_true', help="Do not use this unless you are running the application in a Docker container")
    parser.add_argument('--cutless', action='store_true', help="Enable Cutless Mode feature in the application")
    # Allow extra args to be forwarded (e.g., network name after -- for Clydes)
    args, extra = parser.parse_known_args()

    # Set TOM as default if no other interface is specified
    if not any([args.clydes, args.combreak, args.webui, args.combreakcli]):
        args.tom = True

    if args.tom:
        from GUI import TOM
        TOM()
    elif args.clydes:
        from CLI import clydes
        # Pass through any extra args (e.g., network name after --)
        if extra:
            clydes(extra)
        else:
            clydes()
    elif args.combreak:
        from GUI import CommercialBreaker
        CommercialBreaker()
    elif args.webui:
        from GUI import Absolution
        Absolution()
    elif args.combreakcli:
        from CLI import CommercialBreakerCLI
        CommercialBreakerCLI()

if __name__ == "__main__":
    main()
