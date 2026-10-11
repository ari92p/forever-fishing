import sys

if "--self-test" in sys.argv:
    from fishing_bot.package_check import check
    raise SystemExit(check(sys.argv[-1]))

if "--observe" in sys.argv:
    from fishing_bot.observer import main
else:
    from fishing_bot.app import main

if __name__ == "__main__":
    main()
