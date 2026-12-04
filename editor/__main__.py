"""Open the native TimeCat project library and workshop."""
import sys


def main(arguments=None):
    from editor.native import main as launch
    arguments=list(sys.argv[1:] if arguments is None else arguments)
    return launch([argument for argument in arguments if argument!='--native'])


if __name__=='__main__':main()
