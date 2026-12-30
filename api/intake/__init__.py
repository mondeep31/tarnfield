"""Checks files people send and turns them into the three types the pipeline opens: PDF, XLSX and TXT.

Every file is treated as hostile. `receive.py` runs in the API and never opens one. `child.py` does all the opening and
converting, in a process of its own with limits on time and memory and none of the API's secrets in its environment.
"""
