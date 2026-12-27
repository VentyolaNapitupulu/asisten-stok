import pandas as pd

df = pd.read_excel("data/online_retail_II.xlsx", sheet_name=0)

print(df.shape)
print(df.columns)
print(df.head())
print(df.isna().sum())
print((df["Quantity"] < 0).sum())