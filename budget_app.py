import dash
from dash import dcc, html
import plotly.express as px
import plotly.graph_objects as go
import pandas as pd
import argparse
import os

legend = {

    "Income Categories": [
        "Other Income",
        "Paychecks/Salary",
    ],
    "Savings Categories": [
        "Savings",
        "Investment Income",
        "Retirement Contributions",
    ],
    "Nescessary Categories": [
        "Business",
        "Education",
        "Groceries",
        "Gym",
        "Healthcare/Medical",
        "Home Maintenance",
        "Laundry",
        "Personal Care",
        "Public Transport",
        "Rent",
        "Taxes",
    ],

    "Unescessary Categories": [
        "Coffee Shops",
        "Clothing/Shoes",
        "Electronics",
        "Entertainment",
        "Gasoline/Fuel",
        "Gifts",
        "Hobbies",
        "Home Improvement",
        "Music",
        "Parking",
        "Restaurants",
        "Travel"
    ],

    "Transfer Categories" : [
        "Transfers",
        "Securities Trades",
        "Credit Card Payments",
    ],

    "Buckets": [
        "Unnecessary",
        "Necessary",
        "Total Transfers",
        "Total Savings",
        "Income",
        "Reimbursements",
        "Expenses"
    ]
}


def create_summaries(df):
    # Clean up data
    #df["Category"] = df["Category"].fillna("Uncategorized")
    df["Amount"] = pd.to_numeric(df["Amount"], errors="coerce")

    transfer_cat = ["Transfers", "Credit Card Payments"]
    transfers = df[df["Category"].isin(transfer_cat)]
    df = df[~df["Category"].isin(transfer_cat)]

    investments_cat = ["Savings", "Retirement Contributions", "Securities Trades"]
    investments = df[df["Category"].isin(investments_cat)]
    df = df[~df["Category"].isin(investments_cat)]

    income_cat = ["Paychecks/Salary", "Other Income"]
    income = df[df["Category"].isin(income_cat)]

    ## Everything left over SHOULD be expenses
    expenses = df[~df["Category"].isin(income_cat)]

    # Create summary
    expenses_summary = expenses.groupby("Category").agg(
        Neg=("Amount", lambda x: x[x < 0].sum().round(2)),
        Pos=("Amount", lambda x: x[x > 0].sum().round(2))
    ).reset_index()

    # Add total (positive + negative)
    expenses_summary["Total"] = expenses_summary["Neg"] + expenses_summary["Pos"]

    #expenses_summary = expenses.groupby("Category", as_index=False)["Amount"].sum().round(2)
    income_summary = income.groupby("Category", as_index=False)["Amount"].sum().round(2)
    cashflow_summary = df.groupby("Category", as_index=False)["Amount"].sum().round(2)
    neg_cashflow_summary = cashflow_summary[cashflow_summary["Amount"] < 0].copy()
    neg_cashflow_summary["Amount"] = neg_cashflow_summary["Amount"].abs()  # make positive for readability

    # Combine into one dataframe for plotting
    income_summary = pd.DataFrame({"Category": income_summary["Category"], "Amount": income_summary["Amount"], "Type": "Income"})


    expenses_summary = pd.concat([
        pd.DataFrame({"Category": expenses_summary["Category"], "Amount": expenses_summary["Neg"], "Type": "Expense"}),
        pd.DataFrame({"Category": expenses_summary["Category"], "Amount": expenses_summary["Pos"], "Type": "Reimbursement"})
    ])

    # --- Handle small categories in expenses ---
    total_neg_cashflow = neg_cashflow_summary["Amount"].sum()
    neg_cashflow_summary["Percent"] = neg_cashflow_summary["Amount"] / total_neg_cashflow * 100

    # Split into major vs minor
    major = neg_cashflow_summary[neg_cashflow_summary["Percent"] >= 1].copy()
    other = neg_cashflow_summary[neg_cashflow_summary["Percent"] < 1]

    if not other.empty:
        other_sum = other["Amount"].sum().round(2)
        other_row = pd.DataFrame({
            "Category": ["Other"],
            "Amount": [other_sum],
            "Percent": [other_sum / total_neg_cashflow * 100]
        })
        major = pd.concat([major, other_row], ignore_index=True)

    # Final cleaned version (drop helper column)
    neg_cashflow_summary = major.drop(columns="Percent").reset_index(drop=True)

    return {"income_summary" : income_summary, "expenses_summary": expenses_summary, "neg_cashflow_summary": neg_cashflow_summary}

def create_figs(summaries):

    income_summary = summaries['income_summary']
    expenses_summary = summaries['expenses_summary']
    neg_cashflow_summary = summaries['neg_cashflow_summary']
    
    total_neg_cashflow = neg_cashflow_summary["Amount"].sum()

    # Income chart
    income_fig = px.bar(
        income_summary,
        x="Amount",
        y="Type",
        color="Category",
        title="Income by Category", 
        orientation= 'h'
    )

    # Expenses chart 
    expenses_fig = px.bar(
        expenses_summary,
        x="Category",
        y="Amount",
        color="Type",
        color_discrete_map={"Reimbursement": "green", "Expense": "red"},
        title="Expenses by Category",
        text="Amount"
    )

    # Neg Cashflow Pie chart
    cashflow_fig = px.pie(
        neg_cashflow_summary,
        names="Category", values="Amount",
        title=f"Categories w/ Negative Cashflow (Total: { total_neg_cashflow:.2f})",
    )

    cashflow_fig.update_traces(textinfo="percent+label", hovertemplate="Category=%{label}<br>Amount=$%{value:.2f}")

    return {"income_fig": income_fig, "expenses_fig": expenses_fig, "cashflow_fig": cashflow_fig}

def summarize_income_expenses(df):

    # Drop rows with missing Category or Amount
    df_clean = df.dropna(subset=["Amount", "Category"]).copy()

    # Create Expenses and Income columns directly from Amount
    df_clean["Expenses"] = df_clean["Amount"].apply(lambda x: x if x < 0 else 0)
    df_clean["Income"] = df_clean["Amount"].apply(lambda x: x if x > 0 else 0)
    df_clean["Net"] = df_clean["Expenses"] + df_clean['Income']

    # Group by Category and sum
    summary = df_clean.groupby("Category")[["Expenses", "Income", "Net"]].sum().reset_index()

    return summary

def create_sankey(df):

    summary = summarize_income_expenses(df)

    label_list = legend['Income Categories'] + legend['Savings Categories'] + \
                    legend['Nescessary Categories'] + legend['Buckets'] + legend["Transfer Categories"] +\
                    legend["Unescessary Categories"]

    # Create the edges as a list of touples

    edges = []

    for cat in legend['Income Categories']:
        
        if cat not in summary["Category"].values:
            continue
        
        amt = summary.loc[summary["Category"] == cat, "Income"].item()
        edges.append((label_list.index(cat), label_list.index('Income'), amt)) 
    
    for cat in legend['Savings Categories']:

        if cat not in summary["Category"].values:
            continue

        amt = summary.loc[summary["Category"] == cat, "Income"].item()
        edges.append((label_list.index(cat), label_list.index('Total Savings'), amt))

    for cat in legend['Nescessary Categories']:

        if cat not in summary["Category"].values:
            continue

        amt = summary.loc[summary["Category"] == cat, "Expenses"].item() * -1
        edges.append((label_list.index(cat), label_list.index('Expenses'), amt)) 

    for cat in legend['Unescessary Categories']:

        if cat not in summary["Category"].values:
            continue

        amt = summary.loc[summary["Category"] == cat, "Expenses"].item() * -1
        edges.append((label_list.index(cat), label_list.index('Expenses'), amt)) 

    for cat in legend['Transfer Categories']:

        if cat not in summary["Category"].values:
            continue

        amt = summary.loc[summary["Category"] == cat, "Expenses"].item() * -1
        edges.append((label_list.index(cat), label_list.index('Total Transfers'), amt)) 
    


    fig = go.Figure(data=[go.Sankey(
        node = dict(
            pad = 15,
            thickness = 20,
            line = dict(color = "black", width = 0.5),
            label = label_list,
            color = "blue"
        ),
        link = dict(
            source = [entry[0] for entry in edges], # indices correspond to labels, eg A1, A2, A1, B1, ...
            target = [entry[1] for entry in edges],
            value = [entry[2] for entry in edges]
        )
        )])

    fig.update_layout(title_text="Basic Sankey Diagram", font_size=10)
    fig.show()
    return


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('filename')
    parser.add_argument('-f', '--folder', action="store_true")
    
    args = parser.parse_args()

    app = dash.Dash(__name__)
    
    # Load CSV
    if (args.folder):
        df_list = []
        for root, dirs, files in os.walk(args.filename):
        # 'root' is the current directory being processed
        # 'dirs' is a list of subdirectories in 'root'
        # 'files' is a list of files in 'root'

            # Example: Print all files found
            for file in files:
                full_file_path = os.path.join(root, file)
                df_list.append(pd.read_csv(full_file_path, parse_dates=["Date"], date_format="%m/%d/%y"))

        df = pd.concat(df_list, axis=0)

    else:
        df = pd.read_csv(args.filename, parse_dates=["Date"], date_format="%m/%d/%y")

    summaries = create_summaries(df)
    figs = create_figs(summaries)
    
    # Dash layout
    app.layout = html.Div([
        html.H1("Monthly Cashflow Dashboard"),

        html.Div([
            html.H3("Income and Expenses by Category"),
            dcc.Graph(figure=figs['expenses_fig']),
            dcc.Graph(figure=figs['income_fig'])
        ]),

        html.Div([
            html.H3("Net Cashflow by Category"),
            dcc.Graph(figure=figs['cashflow_fig'])
        ])
    ])

    create_sankey(df)
    app.run(debug=True)

if __name__ == "__main__":
    main()