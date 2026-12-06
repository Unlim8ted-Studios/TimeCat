"""Shared fixed simulation clock for game and editor playtests.

Swept collision substeps remain independent of the outer tick. One 60 Hz tick
avoids running the complete content graph twice per displayed 60 Hz frame.
"""
SIMULATION_HZ=60
STEP=1/SIMULATION_HZ
