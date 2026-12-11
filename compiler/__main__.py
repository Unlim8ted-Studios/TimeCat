import sys

if "--target" in sys.argv:
    position=sys.argv.index("--target")
    target=sys.argv[position+1] if position+1<len(sys.argv) else ""
    del sys.argv[position:position+2]
else:target="native"
if target=="html":
    from compiler.html import main
elif target=="native":
    from compiler.release import main
else:raise SystemExit("Unknown build target: "+target)

if __name__=="__main__":main()
