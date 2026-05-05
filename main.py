import sys
import os
import tkinter as tk

# A szülő mappa hozzáadása a path-hoz, ha a main.py az app/ mappában van futtatva
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from app.gui import AppGUI

def main():
    root = tk.Tk()
    app = AppGUI(root)
    root.mainloop()

if __name__ == "__main__":
    main()
