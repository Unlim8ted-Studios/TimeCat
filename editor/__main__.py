"""Open the native workshop; the HTML reference remains available explicitly."""
import sys


def main(arguments=None):
    arguments=list(sys.argv[1:] if arguments is None else arguments)
    html='--html' in arguments or '--browser' in arguments
    arguments=[argument for argument in arguments if argument not in ('--html','--native')]
    if html:
        from editor.server import main as launch
    else:
        from editor.native import main as launch
    return launch(arguments)


if __name__=='__main__':main()
