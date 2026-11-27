# Coffee sales data

`coffee_hourly_counts.csv` is the project-ready panel derived from the Maven Analytics Coffee Shop Sales workbook. The source describes item-level sales for Maven Roasters, a **fictional** cafe brand operating at three New York locations; it is transaction-like business data, not a census of an operating cafe.

The source workbook is mirrored at a pinned GitHub revision:

- [Original dataset page on Kaggle](https://www.kaggle.com/datasets/ahmedabbas757/coffee-sales)
- [Workbook mirror (pinned revision)](https://github.com/datalopes1/coffee/blob/1de7a10874a1d86e42571f42a45afc30a4161096/data/raw/sales.xlsx)
- [Mirror project README and dataset description](https://github.com/datalopes1/coffee/blob/1de7a10874a1d86e42571f42a45afc30a4161096/README.md)

The source workbook has 149,116 item rows covering 2023-01-01 through 2023-06-30. Of those, 58,416 rows have `product_category` equal to `Coffee`. The prepared panel sums their `transaction_qty` values into 89,250 coffee servings, combines all coffee product types and all three locations, then fills every calendar date x hour from 06:00 through 20:00 with zero counts. Packaged beans, tea, bakery, and other non-coffee categories are excluded. The source records and this derived table represent the chain total across locations, not a single-shop rate; servings are a proxy for customer demand, not unique customer counts.

The mirror's repository has an MIT license for its project code; it does not explicitly state a separate license for the dataset. Consult the original Kaggle dataset terms before redistribution. The workbook is kept under `data/raw/` to make the transformation reproducible.

The simulation does not use this dataset's prices or calculate profit in its source market/currency. It uses counts to estimate an hourly profile, then applies `demand_scale = 1/3` as an equal-store-size assumption to approximate average single-outlet servings. The simulated cafe's price reference comes separately from the Indian survey, modeled prices/profit are INR, and the per-serving cost assumption is ₹50. The source demand level remains a proxy because the survey does not measure purchase volume for a target Indian cafe.

Regenerate the panel after installing requirements:

```bash
python -m scripts.prepare_coffee_dataset
```
