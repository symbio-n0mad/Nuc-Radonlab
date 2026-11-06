#!/usr/bin/env python3
import argparse
import re, os
from pathlib import Path
import matplotlib
matplotlib.use("TkAgg")
import matplotlib.pyplot as plt
import matplotlib.dates as mdates
from matplotlib.ticker import MaxNLocator
from matplotlib.ticker import MultipleLocator, FuncFormatter
import numpy as np
from datetime import datetime, timedelta

data_pattern = re.compile(r'\b\d+\s?\)\s+(\d+)\b')  # RegEx pattern for extracting data points
# ~ data_pattern = re.compile(r'\b5\)\s+(\d+)')  # Single match for debugging purpose
unit_pattern = re.compile(r'[uU]nit\s?:\s+(\w+/\w+)\b')  # re pattern for extracting data unit

## ~ plt.subplots_adjust(bottom=0.2)  # manuell schaffen: mehr Platz unten
## ~ fig.tight_layout()  # Tight layout is nice, but it cuts off the x-label often; ersetzt durch funktional besseres  constrained_layout=True in     fig, ax = plt.subplots(figsize=(10,5), constrained_layout=True)

# ~ def format_status(x, y):
    # ~ """Damit die Statusleiste die aktuelle Einheit zeigt anstatt Stunden - je nach Zoom"""  # hab mich dagegen entschieden, h is besser!
    # ax.format_coord = format_status  # das müsste man beim plot_data noch zufuegen wenn mans aktivieren wollen wuerde!
    # ~ span = ax.get_xlim()[1] - ax.get_xlim()[0]  # sichtbare Breite in Stunden
    # ~ if span < 1500:  
        # ~ return f"x={x:.2f} h, y={y:.2f}"
    # ~ elif span < 4300:  
        # ~ return f"x={x/24:.2f} d, y={y:.2f}"
    # ~ elif span < 8600:  
        # ~ return f"x={x/168:.2f} w, y={y:.2f}"
    # ~ else:  
        # ~ return f"x={x/730:.2f} mo, y={y:.2f}"

def plot_data(data, save_path=None, startdate=None):
    if not data or len(data) < 2:
        print("Error: List needs to contain unit and data!")
        return
    
    unit = data[0]
    try:
        values = [float(v) for v in data[1:]]
    except ValueError:
        print("Error: only numbers as data allowd.")
        return
    # ~ use_date = False
    # ~ startdate = "2025-01-05 08:30"
    # --- Zeitachse vorbereiten ---
    if startdate:
        try:
            start_dt = datetime.strptime(startdate, "%Y-%m-%d %H:%M")
        except ValueError:
            print("Error: wrong value for date, required: 'YYYY-MM-DD HH:MM'")
            return
        
        time = [start_dt + timedelta(hours=i) for i in range(len(values))]
        use_datetime = True
    else:
        time = np.arange(len(values))  # Stunden seit Start
        use_datetime = False
    
    # --- Plot erstellen ---
    fig, ax = plt.subplots(figsize=(10,5), constrained_layout=True)
    ax.plot(time, values, linestyle="-", linewidth=1, color="blue", label="Rn-222 progression")
    
    ax.set_ylabel(f"Activity concentration [{unit}]")
    ax.set_title("Measured Radon in the air")
    ax.grid(True, which='both', axis='both', linestyle='--', alpha=0.7)
    ax.legend()
    
    # --- X-Achse ---
    if use_datetime:
        # ~ locator = mdates.AutoDateLocator()
        # ~ ax.xaxis.set_major_locator(locator)
        locator = mdates.AutoDateLocator()
        formatter = mdates.ConciseDateFormatter(locator)
        ax.xaxis.set_major_locator(locator)
        ax.xaxis.set_major_formatter(formatter)
        fig.autofmt_xdate()
        # ~ def date_formatter(x, pos):
            # ~ span = ax.get_xlim()[1] - ax.get_xlim()[0]
            # ~ if span < 1500:  # Stundenansicht
                # ~ return mdates.num2date(x).strftime("%H:%M")
            # ~ else:  # ab Tagen
                # ~ return mdates.num2date(x).strftime("%Y-%m-%d")
        
        # ~ ax.xaxis.set_major_formatter(FuncFormatter(date_formatter))
        # ~ fig.autofmt_xdate()  # Labels automatisch rotieren
    else:
        def dynamic_formatter(x, pos):
            span = ax.get_xlim()[1] - ax.get_xlim()[0]  # sichtbare Breite in Stunden
            if span < 1500:
                ax.set_xlabel("Time [h]")
                return f"{int(x)}"
            elif span < 4300:
                ax.set_xlabel("Time [days]")
                return f"{int(x//24)}"
            elif span < 8600:
                ax.set_xlabel("Time [weeks]")
                return f"{int(x//168)}"
            else:
                ax.set_xlabel("Time [months]")
                return f"{int(x//730)}"
        
        ax.xaxis.set_major_formatter(FuncFormatter(dynamic_formatter))
        ax.xaxis.set_major_locator(MaxNLocator(nbins=10, integer=True))
    
    max_val = max(values)
    if max_val <= 50:
        interval = 5
    elif max_val <= 100:
        interval = 10
    elif max_val <= 200:
        interval = 20
    elif max_val <= 500:
        interval = 50
    elif max_val <= 1000:
        interval = 100
    elif max_val <= 2000:
        interval = 200
    else:
        interval = 500
    ax.yaxis.set_major_locator(MultipleLocator(interval))
    
    if save_path:
        plt.savefig(save_path, dpi=300)
        print(f"Plot saved as {save_path}")
    else:
        plt.show()

from datetime import datetime, timedelta

def calculate_date(date_str: str, forward: bool, hours: int) -> str:
    """
    Calculate a new date based on an input date, a boolean flag, and a number of hours.

    Args:
        date_str (str): Input date in format 'YYYY-MM-DD HH:MM'.
        forward (bool): If True, add hours to the input date; 
                        if False, subtract hours.
        hours (int): Number of hours to shift the date.

    Returns:
        str: The new date in format 'YYYY-MM-DD HH:MM'.
    """
    # Parse the input string into a datetime object
    input_date = datetime.strptime(date_str, "%Y-%m-%d %H:%M")

    # Create a timedelta with the given hours
    delta = timedelta(hours=hours)

    # Add or subtract depending on the boolean
    if forward:
        new_date = input_date + delta
    else:
        new_date = input_date - delta

    # Return the result formatted back to the same string format
    return new_date.strftime("%Y-%m-%d %H:%M")


# ~ def plot_data_basic(data, save_path=None):  # Probably obsolete function
    # ~ if not data or len(data) < 2:
        # ~ print("Fehler: Liste muss mindestens Einheit + 1 Messwert enthalten.")
        # ~ return
    
    # ~ unit = data[0]
    # ~ try:
        # ~ values = [float(v) for v in data[1:]]
    # ~ except ValueError:
        # ~ print("Fehler: Messwerte müssen Zahlen sein.")
        # ~ return
    
    # ~ time = np.arange(len(values))  # 1 point = 1 hour
    
    # ~ fig, ax = plt.subplots(figsize=(10,5), constrained_layout=True)
    # ~ ax.plot(time, values, linestyle="-", linewidth=1, color="blue", label="Rn-222 progression")
    
    # ~ # Statusleiste-Format (immer 2 Nachkommastellen)
    # ~ ax.format_coord = lambda x, y: f"x={x:.2f} h, y={y:.2f}"
    
    # ~ ax.set_ylabel(f"Activity concentration [{unit}]")
    # ~ ax.set_title("Measured Radon in the air")
    # ~ ax.grid(True, which='both', axis='both', linestyle='--', alpha=0.7)
    # ~ ax.legend()
    
    # ~ # --- Dynamische Formatierung der X-Achse ---
    # ~ def dynamic_formatter(x, pos):
        # ~ """Format für die Achse je nach Zoom-Level"""
        # ~ span = ax.get_xlim()[1] - ax.get_xlim()[0]  # sichtbare Breite in Stunden
        # ~ if span < 1500:  # weniger als ~2 Monate
            # ~ ax.set_xlabel("Time [h]")
            # ~ return f"{int(x)}"
        # ~ elif span < 4300:  # bis ~6 Monate
            # ~ ax.set_xlabel("Time [days]")
            # ~ return f"{int(x//24)}"
        # ~ elif span < 8600:  # bis ~1 Jahr
            # ~ ax.set_xlabel("Time [weeks]")
            # ~ return f"{int(x//168)}"
        # ~ else:  # mehr als 1 Jahr
            # ~ ax.set_xlabel("Time [months]")
            # ~ return f"{int(x//730)}"
    
    # ~ ax.xaxis.set_major_formatter(FuncFormatter(dynamic_formatter))
    
    # ~ # Locator: sorgt für "runde" Ticks (passt sich beim Zoomen mit an)
    # ~ ax.xaxis.set_major_locator(MaxNLocator(nbins=10, integer=True))
    
    # ~ # --- Y-Achse wie gehabt ---
    # ~ max_val = max(values)
    # ~ if max_val <= 50:
        # ~ interval = 5
    # ~ elif max_val <= 100:
        # ~ interval = 10
    # ~ elif max_val <= 200:
        # ~ interval = 20
    # ~ elif max_val <= 500:
        # ~ interval = 50
    # ~ elif max_val <= 1000:
        # ~ interval = 100
    # ~ elif max_val <= 2000:
        # ~ interval = 200
    # ~ else:
        # ~ interval = 500
    # ~ ax.yaxis.set_major_locator(MultipleLocator(interval))
    
    # ~ if save_path:
        # ~ plt.savefig(save_path, dpi=300)
        # ~ print(f"Plot gespeichert als {save_path}")
    # ~ else:
        # ~ plt.show()
    

# ~ def plot_data(data, save_path=None):  # Schon ganz gut aber passt x-Achse nicht an beim Zoomen
    # ~ if not data or len(data) < 2:
        # ~ print("Fehler: Liste muss mindestens Einheit + 1 Messwert enthalten.")
        # ~ return
    
    # ~ unit = data[0]
    # ~ try:
        # ~ values = [float(v) for v in data[1:]]
    # ~ except ValueError:
        # ~ print("Fehler: Messwerte müssen Zahlen sein.")
        # ~ return
    
    # ~ time = list(range(len(values)))  # 1 Punkt = 1 Stunde
    
    # ~ fig, ax = plt.subplots(figsize=(10,5), constrained_layout=True)
    # ~ ax.plot(time, values, linestyle="-", linewidth=1, color="blue", label="Rn-222 progression")
    # ~ ax.format_coord = lambda x, y: f"x={x:.2f}, y={y:.2f}"
    
    # ~ ax.set_ylabel(f"Activity concentration [{unit}]")
    # ~ ax.set_title("Measured Radon in the air")
    # ~ ax.grid(True, which='both', axis='both', linestyle='--', alpha=0.7)
    # ~ ax.legend()
    # ~ ## ~ plt.subplots_adjust(bottom=0.2)  # manuell schaffen: mehr Platz unten
    
    # ~ ## ~ fig.tight_layout()  # Tight layout is nice, but it cuts off the x-label often; ersetzt durch funktional besseres  constrained_layout=True in     fig, ax = plt.subplots(figsize=(10,5), constrained_layout=True)
    
    # ~ n_points = len(values)

    # ~ if n_points < 1500:  
        # ~ ax.set_xlabel("Time [h]")
        # ~ ax.xaxis.set_major_locator(MaxNLocator(nbins=10, integer=True))

    # ~ elif n_points < 4300:  
        # ~ ax.set_xlabel("Time [days]")
        # ~ ax.xaxis.set_major_locator(MultipleLocator(24))
        # ~ ax.xaxis.set_major_formatter(FuncFormatter(lambda x, _: int(x // 24)))

    # ~ elif n_points < 8600:  
        # ~ ax.set_xlabel("Time [weeks]")
        # ~ ax.xaxis.set_major_locator(MultipleLocator(168))
        # ~ ax.xaxis.set_major_formatter(FuncFormatter(lambda x, _: int(x // 168)))

    # ~ else:  
        # ~ ax.set_xlabel("Time [months]")
        # ~ ax.xaxis.set_major_locator(MultipleLocator(730))
        # ~ ax.xaxis.set_major_formatter(FuncFormatter(lambda x, _: int(x // 730)))

    # ~ # Y-Achse wie gehabt
    # ~ max_val = max(values)
    # ~ if max_val <= 50:
        # ~ interval = 5
    # ~ elif max_val <= 100:
        # ~ interval = 10
    # ~ elif max_val <= 200:
        # ~ interval = 20
    # ~ elif max_val <= 500:
        # ~ interval = 50
    # ~ elif max_val <= 1000:
        # ~ interval = 100
    # ~ elif max_val <= 2000:
        # ~ interval = 200
    # ~ else:
        # ~ interval = 500
    # ~ ax.yaxis.set_major_locator(MultipleLocator(interval))
    
    # ~ if save_path:
        # ~ plt.savefig(save_path, dpi=300)
        # ~ print(f"Plot gespeichert als {save_path}")
    # ~ else:
        # ~ plt.show()


# ~ def plot_data(data, save_path=None): # passt xachse an auf basis d anzahl d werte, das funzt halbwegs aber keine x-values bei mausover sowie x-achse beschriftung abgeschnitten
    # ~ if not data or len(data) < 2:
        # ~ print("Fehler: Liste muss mindestens Einheit + 1 Messwert enthalten.")
        # ~ return
    
    # ~ unit = data[0]
    # ~ try:
        # ~ values = [float(v) for v in data[1:]]
    # ~ except ValueError:
        # ~ print("Fehler: Messwerte müssen Zahlen sein.")
        # ~ return
    
    # ~ time = list(range(len(values)))  # 1 Punkt = 1 Stunde
    
    # ~ fig, ax = plt.subplots(figsize=(10,5))
    # ~ ax.plot(time, values, linestyle="-", linewidth=1, color="blue", label="Rn-222 progression")
    
    # ~ ax.set_ylabel(f"Activity concentration [{unit}]")
    # ~ ax.set_title("Measured Radon in the air")
    # ~ ax.grid(True, which='both', axis='both', linestyle='--', alpha=0.7)
    # ~ ax.legend()
    # ~ fig.tight_layout()
    
    # ~ # Dynamische Einheitenwahl für X-Achse
    # ~ n_points = len(values)
    
    # ~ if n_points < 1500:  # Weniger als ~2 Monate → Stunden
        # ~ ax.set_xlabel("Time [h]")
        # ~ ax.xaxis.set_major_locator(MaxNLocator(nbins=10, integer=True))
    
    # ~ elif n_points < 4300:  # Mehr als 1500h ≈ 62d → auf Tage umschalten
        # ~ ax.set_xlabel("Time [days]")
        # ~ ax.set_xticks(range(0, n_points, 24))  # alle 24h = 1d
        # ~ ax.set_xticklabels([f"{t//24}" for t in range(0, n_points, 24)])
    
    # ~ elif n_points < 8600:  # Mehr als ~6 Monate → Wochen
        # ~ ax.set_xlabel("Time [weeks]")
        # ~ ax.set_xticks(range(0, n_points, 168))  # 168h = 1w
        # ~ ax.set_xticklabels([f"{t//168}" for t in range(0, n_points, 168)])
    
    # ~ else:  # Mehr als ~1 Jahr → Monate
        # ~ ax.set_xlabel("Time [months]")
        # ~ ax.set_xticks(range(0, n_points, 730))  # 730h ≈ 1 Monat (30.4 Tage)
        # ~ ax.set_xticklabels([f"{t//730}" for t in range(0, n_points, 730)])
    
    # ~ # Y-Achse wie gehabt: runde Intervalle
    # ~ max_val = max(values)
    # ~ if max_val <= 50:
        # ~ interval = 5
    # ~ elif max_val <= 100:
        # ~ interval = 10
    # ~ elif max_val <= 200:
        # ~ interval = 20
    # ~ elif max_val <= 500:
        # ~ interval = 50
    # ~ elif max_val <= 1000:
        # ~ interval = 100
    # ~ elif max_val <= 2000:
        # ~ interval = 200
    # ~ else:
        # ~ interval = 500
    # ~ ax.yaxis.set_major_locator(MultipleLocator(interval))
    
    # ~ if save_path:
        # ~ plt.savefig(save_path, dpi=300)
        # ~ print(f"Plot gespeichert als {save_path}")
    # ~ else:
        # ~ plt.show()


# ~ def plot_data(data, save_path=None): # keine sonderfunktionalitaeten, grundlegend i.O.
    # ~ if not data or len(data) < 2:
        # ~ print("Fehler: Liste muss mindestens Einheit + 1 Messwert enthalten.")
        # ~ return
    
    # ~ unit = data[0]
    # ~ ## ~ unit = "m³"
    # ~ try:
        # ~ values = [float(v) for v in data[1:]]
    # ~ except ValueError:
        # ~ print("Error: Values need to be numbers")
        # ~ return
    # ~ ## ~ values = data[1:]
    
    # ~ time = list(range(len(values)))  # Generate x values
    
    # ~ plt.figure(figsize=(10,5))
    # ~ plt.plot(time, values, linestyle="-", linewidth=1, color="blue", label="Rn-222 progression")
    
    # ~ plt.xlabel("Time [h]")
    # ~ plt.ylabel(f"Activity concentration [{unit}]")
    # ~ plt.title("Measured Radon in the air")
    # ~ plt.grid(True, which='both', axis='both', linestyle='--', alpha=0.7)
    # ~ plt.legend()
    # ~ plt.tight_layout()
    
    # ~ # X-Achse: maximal 10 Ticks
    # ~ plt.gca().xaxis.set_major_locator(MaxNLocator(nbins=10, integer=True))
    
    # ~ # Y-Achse: „runde“ Intervalle, basierend auf Maximalwert
    # ~ max_val = max(values)
    # ~ # sinnvolles Intervall bestimmen
    # ~ if max_val <= 50:
        # ~ interval = 5
    # ~ elif max_val <= 100:
        # ~ interval = 10
    # ~ elif max_val <= 200:
        # ~ interval = 20
    # ~ elif max_val <= 500:
        # ~ interval = 50
    # ~ elif max_val <= 1000:
        # ~ interval = 100
    # ~ elif max_val <= 2000:
        # ~ interval = 200
    # ~ else:
        # ~ interval = 500  # für sehr hohe Werte
    
    # ~ plt.gca().yaxis.set_major_locator(MultipleLocator(interval))
    
    # ~ if save_path:
        # ~ plt.savefig(save_path, dpi=300)
        # ~ print(f"Plot gespeichert als {save_path}")
    # ~ else:
        # ~ plt.show()
        
def ensure_unique_filename(filename):
    # Get the file name without extension and the extension itself
    base, ext = os.path.splitext(filename)
    
    # Loop to check and modify the filename
    while os.path.exists(filename):
        base += "x"  # Append "x" to the base name
        filename = base + ext  # Combine with the original extension
    
    return filename

def extract_matches(text):
    # alle Gruppen-Treffer einsammeln
    unit_match = unit_pattern.search(text)  # Finds first match as string   
    data_matches = []   
    if unit_match:
        data_matches.append(unit_match.group(1))
    data_matches.extend(data_pattern.findall(text))  # Finds all matches as list
    return data_matches


def main():
    parser = argparse.ArgumentParser(description="Visualising RadonEYE measurements. Takes input from a file or, when available, directly from a radonEYE via bluetooth (slow). To adjust x-axis, a start of measurement date may be provided in different ways.")  # Also available: plotting the average per month, day of the week or clocktime (4 weeks, 7 days, 24 hours).
    parser.add_argument(
        "-i", "--file",
        nargs="+",            # allows for multiple files
        required=True,
        help="One or more files with RadonEYE log data"
    )
    parser.add_argument(
        "-o", "--output",
        help="Optional: Enter filename for output"
    )   
    parser.add_argument(
        '--useStartDate', '-b',
        nargs='?', const=True, type=str, 
        help='Specifies use of start time/date for plotting (format: YYYY-MM-DD HH:MM). If no date-string is provided, system time is polled. (Start date prioritized over end date.)'
    )
    parser.add_argument(
        '--useEndDate', '-e',
        nargs='?', const=True, type=str, 
        help='Specifies use of end time/date for plotting (format: YYYY-MM-DD HH:MM). If no date-string is provided, system time is polled. (Start date prioritized over end date.)'
    )
    parser.add_argument(
        '-f', '--format',
        type=str,
        choices=['txt', 'pdf', 'png'], default='txt',
        help='Specify the output format (default: txt). Accepts txt, pdf, or png.'
    )
    # ~ parser.add_argument(
        # ~ "-r", "--regex",
        # ~ required=True,
        # ~ help="Regex-Ausdruck zum Suchen"
    # ~ )

    args = parser.parse_args()


    results = []

    for filename in args.file:  # Can only handle one file at a time LOGIC DOES NOT FIR but why?
        path = Path(filename)
        if not path.exists():
            print(f"⚠ File not found: {filename}")
            continue

        with path.open("r", encoding="utf-8") as f:
            text = f.read()

        
        # ~ results.extend(data_matches)
        results.append(extract_matches(text))
    # ~ print("HIER:")
    # ~ print(results)
    # ~ print("drueber")
    # ~ current_time = datetime.now().strftime("%Y-%m-%d %H:%M")
    if args.useStartDate is None and args.useEndDate is None:  # No date arguments provided
        startdate = None
    # ~ elif (args.useEndDate is None or args.useStartDate is None) and (args.useEndDate is True or args.useStartDate is True):  # If no date (= None + True) is provided at all
    elif (args.useEndDate is None or args.useEndDate is True) and (args.useStartDate is True or args.useStartDate is None):  # If no date (= None + True) is provided at all
        if args.useEndDate is True:  # Check for endDate-state first
            startdate = calculate_date(datetime.now().strftime("%Y-%m-%d %H:%M"), False, len(results))  # Set current date to end date resp. calculate start date from current date as end
        if args.useStartDate is True:  # Extra check for startDate afterwards to provide priority over endDate-state
            startdate = datetime.now().strftime("%Y-%m-%d %H:%M")  # Set start date to current date
    else:
        if args.useEndDate is not True and args.useEndDate is not None:  # First check
            startdate = calculate_date(args.useEndDate, False, len(results))  # Calculate start date from end date
        if args.useStartDate is not True and args.useStartDate is not None:  # Last check: higher prio
            startdate = args.useStartDate  # Set start date to provided argument/start date


    # Ausgabe
    if args.output:
        outfilename = args.output + '.' + args.format
        if "txt" in args.format:
            for datafile in results:
                with open(ensure_unique_filename(outfilename), "w", encoding="utf-8") as out:
                    for item in datafile:
                        out.write(f"{item}\n")
        elif "png" or "pdf" in args.format:  # At least this should work for multiple files!
            for lst in results:
                plot_data(lst, save_path=ensure_unique_filename(outfilename), startdate=startdate)
    else:
        print("Format rquired: png or pdf")
        # ~ print(results)
        for lst in results:
            plot_data(lst, save_path=None, startdate=startdate)
        # ~ for item in results:
            # ~ print(item)


if __name__ == "__main__":
    main()


        
# ~ def plot_data(data, save_path=None):  # Works, but no nice numbers on axis
    # ~ if not data or len(data) < 2:
        # ~ print("Fehler: Liste muss mindestens Einheit + 1 Messwert enthalten.")
        # ~ return
    
    # ~ unit = data[0]
    # ~ values = data[1:]
    # ~ time = list(range(len(values)))
    
    # ~ plt.figure(figsize=(10,5))
    # ~ plt.plot(time, values, linestyle="-", linewidth=1, color="blue", label="Messwerte")
    
    # ~ plt.xlabel("Time [h]")
    # ~ plt.ylabel(f"Activity concentration [{unit}]")
    # ~ plt.title("Radon Messdaten")
    # ~ plt.grid(True)
    # ~ plt.legend()
    # ~ plt.tight_layout()
    
    # ~ # Y-Achse: maximal 6 sinnvolle Ticks, gerundet
    # ~ plt.gca().yaxis.set_major_locator(MaxNLocator(nbins=6, integer=False))
    
    # ~ # X-Achse: maximal 10 Ticks, auch bei langen Messreihen
    # ~ plt.gca().xaxis.set_major_locator(MaxNLocator(nbins=10, integer=True))
    
    # ~ if save_path:
        # ~ plt.savefig(save_path, dpi=300)
        # ~ print(f"Plot gespeichert als {save_path}")
    # ~ else:
        # ~ plt.show()
