import streamlit as st
import pandas as pd
import io

st.set_page_config(page_title="Dyson Support Report", page_icon="🌀", layout="wide")

st.title("Flipkart Dyson Support Report Processor")
st.markdown("Upload the required Excel files to generate the Dyson net sales and CN (Credit Note) summary.")

# ── File Uploaders ──────────────────────────────────────────────────────────
st.header("📁 Step 1: Upload Input Files")

col1, col2, col3 = st.columns(3)
with col1:
    sales_file = st.file_uploader("Sales Tax Report (Sales Report sheet)", type=["xlsx"], key="sales")
with col2:
    pm_file = st.file_uploader("FK PM.xlsx (Purchase Master)", type=["xlsx"], key="pm")
with col3:
    support_file_upload = st.file_uploader("Snaphire Commercial File (Snaphire Flipkart sheet)", type=["xlsx"], key="support")

# ── Processing ──────────────────────────────────────────────────────────────
if sales_file and pm_file and support_file_upload:
    st.header("⚙️ Step 2: Processing Data")

    with st.spinner("Reading and cleaning Sales Tax Report..."):
        sales_report = pd.read_excel(sales_file, sheet_name="Sales Report")

        cols_to_convert = [
            "Item Quantity", "Price before discount", "Total Discount",
            "Seller Share", "Bank Offer Share",
            "Price after discount (Price before discount-Total discount)",
            "Shipping Charges", "Final Invoice Amount (Price after discount+Shipping Charges)",
            "Taxable Value (Final Invoice Amount -Taxes)",
            "CST Rate", "CST Amount", "VAT Rate", "VAT Amount",
            "Luxury Cess Rate", "Luxury Cess Amount",
            "IGST Rate", "IGST Amount",
            "CGST Rate", "CGST Amount",
            "SGST Rate (or UTGST as applicable)", "SGST Amount (Or UTGST as applicable)",
            "TCS IGST Rate", "TCS IGST Amount",
            "TCS CGST Rate", "TCS CGST Amount",
            "TCS SGST Rate", "TCS SGST Amount",
            "Total TCS Deducted", "Buyer Invoice Amount",
            "Usual Price", "TDS Rate", "TDS Amount"
        ]

        for col in cols_to_convert:
            if col in sales_report.columns:
                sales_report[col] = (
                    sales_report[col]
                    .astype(str)
                    .str.replace(",", "", regex=False)
                    .str.strip()
                )
                sales_report[col] = pd.to_numeric(sales_report[col], errors="coerce")

        for col in ["FSN", "SKU", "Product Title/Description"]:
            if col in sales_report.columns:
                sales_report[col] = sales_report[col].astype(str).str.strip('"')

    with st.spinner("Merging with Purchase Master (Brand lookup)..."):
        purchase = pd.read_excel(pm_file)
        sales_report.columns = sales_report.columns.str.strip()
        purchase.columns = purchase.columns.str.strip()

        purchase = purchase.rename(columns={
            purchase.columns[0]: "FSN",
            purchase.columns[5]: "Brand"
        })

        sales_report = sales_report.merge(purchase[["FSN", "Brand"]], on="FSN", how="left")

        cols = list(sales_report.columns)
        fsn_index = cols.index("FSN")
        cols.insert(fsn_index + 1, cols.pop(cols.index("Brand")))
        sales_report = sales_report[cols]

        sales_report["Brand"] = sales_report["Brand"].astype(str).str.strip().str.title()

    with st.spinner("Filtering Dyson brand..."):
        sales_report = sales_report[sales_report["Brand"] == "Dyson"]

    # Splits
    Return = sales_report[sales_report["Event Type"] == "Return"]
    NetSale = sales_report[sales_report["Event Type"] == "Sale"].copy()

    return_set = set(Return["Order Item ID"])
    NetSale["Return Match"] = NetSale["Order Item ID"].where(
        NetSale["Order Item ID"].isin(return_set), ""
    )

    cols = list(NetSale.columns)
    idx = cols.index("Order Item ID")
    cols.insert(idx + 1, cols.pop(cols.index("Return Match")))
    NetSale = NetSale[cols]
    NetSale = NetSale[NetSale["Return Match"] == ""]

    # FSN Pivot
    pivot_fsn = (
        sales_report.pivot_table(index="FSN", values="Item Quantity", aggfunc="sum")
        .sort_values(by="Item Quantity", ascending=False)
        .reset_index()
    )

    with st.spinner("Processing Snaphire Commercial File..."):
        support_file = pd.read_excel(support_file_upload, sheet_name="Snaphire Flipkart", header=1)

        qty_map = pivot_fsn.set_index("FSN")["Item Quantity"]
        support_file["Qty"] = support_file["FSN"].map(qty_map).fillna(0)
        support_file["Qty"] = pd.to_numeric(support_file["Qty"], errors="coerce").fillna(0)
        support_file["CN Value"] = pd.to_numeric(support_file["CN Value"], errors="coerce").fillna(0)
        support_file["Total CN"] = support_file["Qty"] * support_file["CN Value"]
        support_file["Total CN"] = pd.to_numeric(support_file["Total CN"], errors="coerce").fillna(0)
        support_file["Base"] = support_file["Total CN"] / 1.18

        purchase["FSN"] = purchase["FSN"].astype(str).str.strip().str.strip('"').str.lower()
        support_file["FSN"] = support_file["FSN"].astype(str).str.strip().str.strip('"').str.lower()
        purchase = purchase.drop_duplicates(subset="FSN", keep="first")
        purchase_map = purchase.set_index("FSN")["Brand"]
        support_file["Brand"] = support_file["FSN"].map(purchase_map)

    st.success("✅ Processing complete!")

    # ── Summary KPIs ────────────────────────────────────────────────────────
    st.header("📊 Step 3: Summary")

    total_sales = len(NetSale)
    total_returns = len(Return)
    total_qty_sold = int(NetSale["Item Quantity"].sum()) if "Item Quantity" in NetSale.columns else 0
    total_cn = support_file["Total CN"].sum()
    total_base = support_file["Base"].sum()

    k1, k2, k3, k4, k5 = st.columns(5)
    k1.metric("Net Sales (Orders)", total_sales)
    k2.metric("Returns", total_returns)
    k3.metric("Qty Sold (Net)", total_qty_sold)
    k4.metric("Total CN (₹)", f"₹{total_cn:,.0f}")
    k5.metric("Base CN (ex-GST) (₹)", f"₹{total_base:,.0f}")

    # ── Tabs ────────────────────────────────────────────────────────────────
    st.header("📋 Step 4: Detailed Data")
    tab1, tab2, tab3, tab4 = st.tabs(["Net Sales", "Returns", "FSN Qty Pivot", "CN Summary (Support File)"])

    with tab1:
        st.subheader(f"Net Sales — {len(NetSale)} orders (Dyson, no returns)")
        st.dataframe(NetSale.reset_index(drop=True), use_container_width=True)

        buf = io.BytesIO()
        NetSale.to_excel(buf, index=False)
        st.download_button("⬇️ Download Net Sales", buf.getvalue(), "dyson_net_sales.xlsx",
                           mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")

    with tab2:
        st.subheader(f"Returns — {len(Return)} orders")
        st.dataframe(Return.reset_index(drop=True), use_container_width=True)

        buf2 = io.BytesIO()
        Return.to_excel(buf2, index=False)
        st.download_button("⬇️ Download Returns", buf2.getvalue(), "dyson_returns.xlsx",
                           mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")

    with tab3:
        st.subheader("Item Quantity by FSN (all Dyson events)")
        st.dataframe(pivot_fsn, use_container_width=True)

        buf3 = io.BytesIO()
        pivot_fsn.to_excel(buf3, index=False)
        st.download_button("⬇️ Download FSN Pivot", buf3.getvalue(), "dyson_fsn_pivot.xlsx",
                           mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")

    with tab4:
        st.subheader("Snaphire Commercial File — with Qty, Total CN & Base")
        display_cols = ["Category", "FSN", "PRODUCT NAME", "Model", "Availability",
                        "SSP", "CN Value", "Qty", "Total CN", "Base", "Brand"]
        display_cols = [c for c in display_cols if c in support_file.columns]
        display_df = support_file[display_cols].copy()

        # Build Grand Total row
        numeric_cols = ["SSP", "CN Value", "Qty", "Total CN", "Base"]
        total_row = {col: "" for col in display_cols}
        total_row["PRODUCT NAME"] = "Grand Total"
        for col in numeric_cols:
            if col in display_cols:
                total_row[col] = display_df[col].sum()

        grand_total_df = pd.DataFrame([total_row])
        display_with_total = pd.concat([display_df, grand_total_df], ignore_index=True)

        # Style the last (Grand Total) row
        def highlight_total(row):
            if row.name == len(display_with_total) - 1:
                return ["background-color: #1f3864; color: white; font-weight: bold"] * len(row)
            return [""] * len(row)

        styled = display_with_total.style.apply(highlight_total, axis=1).format(
            {col: lambda x: f"₹{x:,.2f}" if isinstance(x, (int, float)) else x
             for col in ["SSP", "CN Value", "Total CN", "Base"]},
            na_rep=""
        )

        st.dataframe(styled, use_container_width=True, hide_index=True)

        # Download includes grand total row
        buf4 = io.BytesIO()
        display_with_total.to_excel(buf4, index=False)
        st.download_button("⬇️ Download CN Summary", buf4.getvalue(), "dyson_cn_summary.xlsx",
                           mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")

else:
    st.info("👆 Please upload all three files above to begin processing.")
    with st.expander("ℹ️ What does this app do?"):
        st.markdown("""
This tool replicates the Dyson Flipkart sales processing notebook:

1. **Sales Tax Report** — Reads the `Sales Report` sheet, cleans numeric columns, strips quotes from FSN/SKU fields.
2. **FK PM (Purchase Master)** — Looks up `Brand` by `FSN` and merges into the sales data.
3. **Filter Dyson** — Keeps only rows where `Brand == Dyson`.
4. **Separate Sales & Returns** — Splits into `Sale` and `Return` event types.
5. **Return Match** — Flags sales orders that have a corresponding return.
6. **Net Sales** — Sales orders with no matching return.
7. **FSN Quantity Pivot** — Total items sold per FSN.
8. **Snaphire Commercial File** — Maps sold quantities onto the commercial file and computes:
   - `Total CN = Qty × CN Value`
   - `Base = Total CN / 1.18` (ex-GST)
        """)