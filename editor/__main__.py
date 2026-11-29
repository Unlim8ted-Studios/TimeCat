import sys
if "--native" in sys.argv:
    sys.argv.remove("--native")
    from editor.native import main
else:
    from editor.server import main

if __name__ == "__main__":main()
