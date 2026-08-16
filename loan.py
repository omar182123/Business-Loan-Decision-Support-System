from tkinter import *
from tkinter import messagebox
import sqlite3
import os
import webbrowser

## ── Named constants ──────
DB_FILE   = "loan_records.db"
TXT_FILE  = "loan_report.txt"
HTML_FILE = "loan_report.html"



##DATABASE FUNCTIONS_____________________________________________________


##Create the SQLite database and tables if they do not already exist.
def setupDatabase():
    conn   = sqlite3.connect(DB_FILE)
    cursor = conn.cursor()

    ## Table 1 – stores each loan calculation result
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS loan_records (
            id                INTEGER PRIMARY KEY AUTOINCREMENT,
            loan_amount       REAL,
            annual_rate       REAL,
            loan_years        INTEGER,
            monthly_income    REAL,
            monthly_expenses  REAL,
            monthly_repayment REAL,
            total_repayment   REAL,
            total_interest    REAL,
            monthly_surplus   REAL,
            affordability     TEXT
        )
    """)

    ## Table 2 – lookup table for affordability categories
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS affordability_categories (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            status      TEXT,
            description TEXT
        )
    """)

    ##Seed category table once only
    cursor.execute("SELECT COUNT(*) FROM affordability_categories")
    if cursor.fetchone()[0] == 0:
        cursor.execute("""
            INSERT INTO affordability_categories (status, description)
            VALUES
            ('Affordable',     'Monthly cash surplus is 0 or more'),
            ('Not Affordable', 'Monthly cash surplus is less than 0')
        """)

    conn.commit()
    conn.close()


##Insert one loan calculation record into the database.
## If All values have already been validated and calculated.
def insertRecord(fLoanAmount, fAnnualRate, iLoanYears,
                 fMonthlyIncome, fMonthlyExpenses,
                 fMonthlyRepayment, fTotalRepayment,
                 fTotalInterest, fMonthlySurplus, sAffordability):
    conn   = sqlite3.connect(DB_FILE)
    cursor = conn.cursor()
    cursor.execute("""
        INSERT INTO loan_records
        (loan_amount, annual_rate, loan_years, monthly_income,
         monthly_expenses, monthly_repayment, total_repayment,
         total_interest, monthly_surplus, affordability)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, (fLoanAmount, fAnnualRate, iLoanYears, fMonthlyIncome,
          fMonthlyExpenses, fMonthlyRepayment, fTotalRepayment,
          fTotalInterest, fMonthlySurplus, sAffordability))
    conn.commit()
    conn.close()


##Retrieve all records and show them in the listbox.
## If Database and tables already exist.
def queryDatabase(lstRecords):
    conn   = sqlite3.connect(DB_FILE)
    cursor = conn.cursor()

    ## Multi-table query joining loan_records with affordability_categories
    ## Uses calculated field (monthly_repayment * loan_years * 12) as alias
    ## Uses aggregate COUNT per affordability status
    cursor.execute("""
        SELECT lr.id,
               lr.loan_amount,
               lr.annual_rate,
               lr.loan_years,
               lr.monthly_repayment,
               lr.monthly_surplus,
               lr.affordability,
               ac.description
        FROM loan_records lr
        JOIN affordability_categories ac
             ON lr.affordability = ac.status
        ORDER BY lr.id DESC
    """)
    rows = cursor.fetchall()

    ## Aggregate query: count and average repayment per affordability status
    cursor.execute("""
        SELECT affordability,
               COUNT(*)        AS total_records,
               AVG(monthly_repayment) AS avg_repayment,
               MIN(loan_amount)       AS min_loan,
               MAX(loan_amount)       AS max_loan
        FROM loan_records
        GROUP BY affordability
    """)
    summaryRows = cursor.fetchall()
    conn.close()

    ## Populate listbox
    lstRecords.delete(0, END)
    lstRecords.insert(END, f"{'ID':<5} {'Loan $':<12} {'Rate%':<8} "
                           f"{'Yrs':<5} {'Repay $':<12} "
                           f"{'Surplus $':<12} {'Status':<16}")
    lstRecords.insert(END, "-" * 72)
    for row in rows:
        sLine = (f"{row[0]:<5} {row[1]:<12.2f} {row[2]:<8.2f} "
                 f"{row[3]:<5} {row[4]:<12.2f} "
                 f"{row[5]:<12.2f} {row[6]:<16}")
        lstRecords.insert(END, sLine)

    if summaryRows:
        lstRecords.insert(END, "")
        lstRecords.insert(END, "── Summary by Affordability Status ──")
        lstRecords.insert(END, f"{'Status':<16} {'Count':<8} "
                               f"{'Avg Repay $':<14} "
                               f"{'Min Loan $':<12} {'Max Loan $':<12}")
        lstRecords.insert(END, "-" * 72)
        for s in summaryRows:
            sLine = (f"{s[0]:<16} {s[1]:<8} {s[2]:<14.2f} "
                     f"{s[3]:<12.2f} {s[4]:<12.2f}")
            lstRecords.insert(END, sLine)


## CALCULATION FUNCTIONS_____________________________________________________

##Calculate the monthly repayment using the standard loan formula. If rate is 0, use M = P / n.
## when fPrincipal > 0, iYears > 0, fAnnualRatePct >= 0
def calculateMonthlyRepayment(fPrincipal, fAnnualRatePct, iYears):
    iN = iYears * 12
    if fAnnualRatePct == 0:
        return fPrincipal / iN
    fR = fAnnualRatePct / 100 / 12
    fM = fPrincipal * fR * (1 + fR) ** iN / ((1 + fR) ** iN - 1)
    return fM


##Calculate total repayment amount.
def calculateTotalRepayment(fMonthlyRepayment, iYears):
    return fMonthlyRepayment * iYears * 12


##Calculate total interest paid.
def calculateTotalInterest(fTotalRepayment, fPrincipal):
    return fTotalRepayment - fPrincipal


##Calculate monthly cash surplus.
def calculateMonthlySurplus(fIncome, fExpenses, fMonthlyRepayment):
    return fIncome - fExpenses - fMonthlyRepayment


##Determine affordability based on monthly surplus.
##'Affordable' if surplus >= 0, else 'Not Affordable'
def determineAffordability(fMonthlySurplus):
    if fMonthlySurplus >= 0:
        return "Affordable"
    return "Not Affordable"



## FILE FUNCTIONS_____________________________________________________

##Save loan calculation results to a .txt file (append).
##It work WHEN all parameters are already validated.
def saveToTxt(fLoanAmount, fAnnualRate, iLoanYears,
              fMonthlyIncome, fMonthlyExpenses,
              fMonthlyRepayment, fTotalRepayment,
              fTotalInterest, fMonthlySurplus, sAffordability):
    outfile = open(TXT_FILE, 'a')
    outfile.write("=" * 50 + "\n")
    outfile.write("LOAN CALCULATION REPORT\n")
    outfile.write("=" * 50 + "\n")
    outfile.write(f"Loan Amount:        ${fLoanAmount:,.2f}\n")
    outfile.write(f"Annual Rate:         {fAnnualRate:.2f}%\n")
    outfile.write(f"Loan Term:           {iLoanYears} years\n")
    outfile.write(f"Monthly Income:     ${fMonthlyIncome:,.2f}\n")
    outfile.write(f"Monthly Expenses:   ${fMonthlyExpenses:,.2f}\n")
    outfile.write("-" * 50 + "\n")
    outfile.write(f"Monthly Repayment:  ${fMonthlyRepayment:,.2f}\n")
    outfile.write(f"Total Repayment:    ${fTotalRepayment:,.2f}\n")
    outfile.write(f"Total Interest:     ${fTotalInterest:,.2f}\n")
    outfile.write(f"Monthly Surplus:    ${fMonthlySurplus:,.2f}\n")
    outfile.write(f"Affordability:       {sAffordability}\n")
    outfile.write("=" * 50 + "\n\n")
    outfile.close()


##Read and return contents of the text report file.
def readTxtFile():
    if not os.path.isfile(TXT_FILE):
        return "No saved records found."
    infile = open(TXT_FILE, 'r')
    sContent = infile.read()
    infile.close()
    return sContent


##Generate an HTML report and open it in the browser.
def generateHtmlReport(fLoanAmount, fAnnualRate, iLoanYears,
                       fMonthlyIncome, fMonthlyExpenses,
                       fMonthlyRepayment, fTotalRepayment,
                       fTotalInterest, fMonthlySurplus, sAffordability):
    sColour = "#28a745" if sAffordability == "Affordable" else "#dc3545"
    sHtml = f"""<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <title>Loan Report</title>
    <style>
        body  {{ font-family: Arial, sans-serif; margin: 40px; }}
        h1    {{ color: #2c3e50; }}
        table {{ border-collapse: collapse; width: 60%; margin-top: 20px; }}
        th    {{ background-color: #3174a3; color: white;
                 padding: 10px; text-align: left; }}
        td    {{ padding: 8px; border: 1px solid #ccc; }}
        tr:nth-child(ODD) {{ background-color: #d0e0eb; }}
        .status {{ font-weight: bold; color: {sColour}; font-size: 1.2em; }}
    </style>
</head>
<body>
    <h1>Business Loan Repayment Report</h1>
    <h2>Input Values</h2>
    <table>
        <tr><th>Input</th><th>Value</th></tr>
        <tr><td>Loan Amount</td><td>${fLoanAmount:,.2f}</td></tr>
        <tr><td>Annual Interest Rate</td><td>{fAnnualRate:.2f}%</td></tr>
        <tr><td>Loan Term</td><td>{iLoanYears} years</td></tr>
        <tr><td>Monthly Income</td><td>${fMonthlyIncome:,.2f}</td></tr>
        <tr><td>Monthly Expenses</td><td>${fMonthlyExpenses:,.2f}</td></tr>
    </table>
    <h2>Calculated Results</h2>
    <table>
        <tr><th>Output</th><th>Value</th></tr>
        <tr><td>Monthly Repayment</td><td>${fMonthlyRepayment:,.2f}</td></tr>
        <tr><td>Total Repayment</td><td>${fTotalRepayment:,.2f}</td></tr>
        <tr><td>Total Interest Paid</td><td>${fTotalInterest:,.2f}</td></tr>
        <tr><td>Monthly Cash Surplus</td><td>${fMonthlySurplus:,.2f}</td></tr>
    </table>
    <h2>Affordability Status</h2>
    <p class="status">{sAffordability}</p>
</body>
</html>"""
    outfile = open(HTML_FILE, 'w')
    outfile.write(sHtml)
    outfile.close()
    webbrowser.open(HTML_FILE)



## Graphical User Interface EVENT HANDLERS____________________________________

##Read inputs, validate, calculate, and display results. TRY EXCEPT ERROR HANDLE
def calculate():
    try:
        fLoanAmount      = float(entLoanAmount.get())
        fAnnualRate      = float(entAnnualRate.get())
        iLoanYears       = int(entLoanYears.get())
        fMonthlyIncome   = float(entMonthlyIncome.get())
        fMonthlyExpenses = float(entMonthlyExpenses.get())
    except ValueError:
        messagebox.showerror("Input Error",
            "Please enter valid numbers in all fields.")
        return

    ##Validate inputs
    if fLoanAmount <= 0:
        messagebox.showerror("Input Error", "Loan amount must be greater than 0.")
        return
    if fAnnualRate < 0:
        messagebox.showerror("Input Error", "Annual interest rate cannot be negative")
        return
    if iLoanYears <= 0:
        messagebox.showerror("Input Error", "Loan term must be at least 1 year.")
        return
    if fMonthlyIncome <= 0:
        messagebox.showerror("Input Error", "Monthly income must be greater than 0.")
        return
    if fMonthlyExpenses < 0:
        messagebox.showerror("Input Error", "Monthly expenses cannot be negative.")
        return

    ##Perform calculations FUNCTION CALL
    fMonthlyRepayment = calculateMonthlyRepayment(fLoanAmount, fAnnualRate, iLoanYears)
    fTotalRepayment   = calculateTotalRepayment(fMonthlyRepayment, iLoanYears)
    fTotalInterest    = calculateTotalInterest(fTotalRepayment, fLoanAmount)
    fMonthlySurplus   = calculateMonthlySurplus(fMonthlyIncome, fMonthlyExpenses,
                                                fMonthlyRepayment)
    sAffordability    = determineAffordability(fMonthlySurplus)

    ##Display results using StringVar and readonly Entry widgets
    varMonthlyRepayment.set(f"${fMonthlyRepayment:,.2f}")
    varTotalRepayment.set(f"${fTotalRepayment:,.2f}")
    varTotalInterest.set(f"${fTotalInterest:,.2f}")
    varMonthlySurplus.set(f"${fMonthlySurplus:,.2f}")
    varAffordability.set(sAffordability)

    ##Colour-code affordability label
    if sAffordability == "Affordable":
        entAffordability.config(foreground="green")
    else:
        entAffordability.config(foreground="red")

    ##Store results in global variables for save/HTML functions
    global gfLoanAmount, gfAnnualRate, giLoanYears
    global gfMonthlyIncome, gfMonthlyExpenses
    global gfMonthlyRepayment, gfTotalRepayment
    global gfTotalInterest, gfMonthlySurplus, gsAffordability

    gfLoanAmount      = fLoanAmount
    gfAnnualRate      = fAnnualRate
    giLoanYears       = iLoanYears
    gfMonthlyIncome   = fMonthlyIncome
    gfMonthlyExpenses = fMonthlyExpenses
    gfMonthlyRepayment = fMonthlyRepayment
    gfTotalRepayment  = fTotalRepayment
    gfTotalInterest   = fTotalInterest
    gfMonthlySurplus  = fMonthlySurplus
    gsAffordability   = sAffordability


##Save results to text file and show confirmation.
def saveResults():
    try:
        saveToTxt(gfLoanAmount, gfAnnualRate, giLoanYears,
                  gfMonthlyIncome, gfMonthlyExpenses,
                  gfMonthlyRepayment, gfTotalRepayment,
                  gfTotalInterest, gfMonthlySurplus, gsAffordability)
        messagebox.showinfo("Saved", f"Results saved to {TXT_FILE}")
    except NameError:
        messagebox.showwarning("No Data", "Please calculate results first.")


##Save to database and refresh the listbox.
def saveToDatabase():
    try:
        insertRecord(gfLoanAmount, gfAnnualRate, giLoanYears,
                     gfMonthlyIncome, gfMonthlyExpenses,
                     gfMonthlyRepayment, gfTotalRepayment,
                     gfTotalInterest, gfMonthlySurplus, gsAffordability)
        queryDatabase(lstRecords)
        messagebox.showinfo("Database", "Record saved to database.")
    except NameError:
        messagebox.showwarning("No Data", "Please calculate results first.")


##Generate and open the HTML report.
def htmlReport():
    try:
        generateHtmlReport(gfLoanAmount, gfAnnualRate, giLoanYears,
                           gfMonthlyIncome, gfMonthlyExpenses,
                           gfMonthlyRepayment, gfTotalRepayment,
                           gfTotalInterest, gfMonthlySurplus, gsAffordability)
        messagebox.showinfo("HTML Report", f"Report saved to {HTML_FILE}")
    except NameError:
        messagebox.showwarning("No Data", "Please calculate results first.")


##Clear all input and output fields. In GUI
def clearAll():
    entLoanAmount.delete(0, END)
    entAnnualRate.delete(0, END)
    entLoanYears.delete(0, END)
    entMonthlyIncome.delete(0, END)
    entMonthlyExpenses.delete(0, END)
    varMonthlyRepayment.set("")
    varTotalRepayment.set("")
    varTotalInterest.set("")
    varMonthlySurplus.set("")
    varAffordability.set("")
    entAffordability.config(foreground="black")


##Close the application. GUI
def exitApp():
    window.destroy()



## MAIN PROGRAM  Graphical User Interface

##database Initialise 
setupDatabase()

##Create main window ---- GUI
window = Tk()
window.title("Loan Decision Support System")
window.resizable(False, False)


lblTitle = Label(window,
                 text="Business Loan Decision Support System",
                 font=("Arial",14, "bold"),
                 bg="#1c5081", fg="white",
                 padx=10, pady=8)
lblTitle.grid(row=0, column=0, columnspan=4, sticky=EW, padx=5, pady=5)

##Inputs
lblInputHeader = Label(window, text="── Inputs ──",
                       font=("Arial", 10, "bold"), fg="#1c5081")
lblInputHeader.grid(row=1, column=0, columnspan=2, pady=(8, 2))

lblLoanAmount = Label(window, text="Loan Amount ($):", anchor=W)
lblLoanAmount.grid(row=2, column=0, sticky=W, padx=(10, 5), pady=4)
entLoanAmount = Entry(window, width=18)
entLoanAmount.grid(row=2, column=1, sticky=W, padx=5, pady=4)

lblAnnualRate = Label(window, text="Annual Interest Rate (%):", anchor=W)
lblAnnualRate.grid(row=3, column=0, sticky=W, padx=(10, 5), pady=4)
entAnnualRate = Entry(window, width=18)
entAnnualRate.grid(row=3, column=1, sticky=W, padx=5, pady=4)

lblLoanYears = Label(window, text="Loan Term (years):", anchor=W)
lblLoanYears.grid(row=4, column=0, sticky=W, padx=(10, 5), pady=4)
entLoanYears = Entry(window, width=18)
entLoanYears.grid(row=4, column=1, sticky=W, padx=5, pady=4)

lblMonthlyIncome = Label(window, text="Monthly Income ($):", anchor=W)
lblMonthlyIncome.grid(row=5, column=0, sticky=W, padx=(10, 5), pady=4)
entMonthlyIncome = Entry(window, width=18)
entMonthlyIncome.grid(row=5, column=1, sticky=W, padx=5, pady=4)

lblMonthlyExpenses = Label(window, text="Monthly Expenses ($):", anchor=W)
lblMonthlyExpenses.grid(row=6, column=0, sticky=W, padx=(10, 5), pady=4)
entMonthlyExpenses = Entry(window, width=18)
entMonthlyExpenses.grid(row=6, column=1, sticky=W, padx=5, pady=4)

##Outputs
lblOutputHeader = Label(window, text="── Results ──",
                        font=("Arial", 10, "bold"), fg="#1c5081")
lblOutputHeader.grid(row=1, column=2, columnspan=2, pady=(8, 2))

lblMonthlyRepayment = Label(window, text="Monthly Repayment ($):", anchor=W)
lblMonthlyRepayment.grid(row=2, column=2, sticky=W, padx=(20, 5), pady=4)
varMonthlyRepayment = StringVar()
entMonthlyRepayment = Entry(window, textvariable=varMonthlyRepayment,
                            state="readonly", width=18)
entMonthlyRepayment.grid(row=2, column=3, sticky=W, padx=5, pady=4)

lblTotalRepayment = Label(window, text="Total Repayment ($):", anchor=W)
lblTotalRepayment.grid(row=3, column=2, sticky=W, padx=(20, 5), pady=4)
varTotalRepayment = StringVar()
entTotalRepayment = Entry(window, textvariable=varTotalRepayment,
                          state="readonly", width=18)
entTotalRepayment.grid(row=3, column=3, sticky=W, padx=5, pady=4)

lblTotalInterest = Label(window, text="Total Interest Paid ($):", anchor=W)
lblTotalInterest.grid(row=4, column=2, sticky=W, padx=(20, 5), pady=4)
varTotalInterest = StringVar()
entTotalInterest = Entry(window, textvariable=varTotalInterest,
                         state="readonly", width=18)
entTotalInterest.grid(row=4, column=3, sticky=W, padx=5, pady=4)

lblMonthlySurplus = Label(window, text="Monthly Cash Surplus ($):", anchor=W)
lblMonthlySurplus.grid(row=5, column=2, sticky=W, padx=(20, 5), pady=4)
varMonthlySurplus = StringVar()
entMonthlySurplus = Entry(window, textvariable=varMonthlySurplus,
                          state="readonly", width=18)
entMonthlySurplus.grid(row=5, column=3, sticky=W, padx=5, pady=4)

lblAffordability = Label(window, text="Affordability:", anchor=W)
lblAffordability.grid(row=6, column=2, sticky=W, padx=(20, 5), pady=4)
varAffordability = StringVar()
entAffordability = Entry(window, textvariable=varAffordability,
                         state="readonly", width=18,
                         font=("Arial", 10, "bold"))
entAffordability.grid(row=6, column=3, sticky=W, padx=5, pady=4)

##Buttons
btnCalculate = Button(window, text="Calculate",
                      command=calculate, bg="#067029", fg="white", font=("Arial",10,  "bold"),
                      width=10)
btnCalculate.grid(row=7, column=0, padx=8, pady=10)

btnSave = Button(window, text="Save",
                 command=saveResults, bg="#17a589", fg="white", font=("Arial",10,  "bold"),
                 width=10)
btnSave.grid(row=7, column=1, padx=8, pady=10)

btnDatabase = Button(window, text="Database",
                     command=saveToDatabase, bg="#1a5276", fg="white", font=("Arial",10,  "bold"),
                     width=10)
btnDatabase.grid(row=7, column=2, padx=8, pady=10)

btnHtml = Button(window, text="HTML Report",
                 command=htmlReport, bg="#c38c16", fg="white", font=("Arial",10,  "bold"),
                 width=10)
btnHtml.grid(row=7, column=3, padx=8, pady=10)

btnClear = Button(window, text="Clear",
                  command=clearAll, bg="#535c5d", fg="white", font=("Arial",10,  "bold"),
                  width=10)
btnClear.grid(row=8, column=0, padx=8, pady=5)

btnExit = Button(window, text="Exit",
                 command=exitApp, bg="#af1e10", fg="white",font=("Arial",10,  "bold"),
                 width=10)
btnExit.grid(row=8, column=3, padx=8, pady=5)

##Database Records Listbox with scrollbar
lblDbHeader = Label(window, text="── Saved Database Records ──",
                    font=("Arial", 10, "bold"), fg="#2c7873")
lblDbHeader.grid(row=9, column=0, columnspan=4, pady=(10, 2))

yscroll = Scrollbar(window, orient=VERTICAL)
lstRecords = Listbox(window, width=90, height=10,
                     yscrollcommand=yscroll.set,
                     font=("Courier", 9))
yscroll.config(command=lstRecords.yview)

lstRecords.grid(row=10, column=0, columnspan=3,
                padx=(10, 0), pady=(0, 10), sticky=NSEW)
yscroll.grid(row=10, column=3, sticky=NS, pady=(0, 10))

##Load existing records on startup
queryDatabase(lstRecords)

##Start the GUI event loop
window.mainloop()
