One important thing for FinSight AI
Later, when a new virtual transaction comes from FastAPI, we will load the same saved artifact:

preprocessor = joblib.load(    "saved_models/preprocessing/preprocessor.pkl")
live_features = preprocessor.transform(new_transaction)


This is how we maintain consistency between historical training data and live transactions.

One caution: the incoming transaction must first be converted into exactly the same raw feature columns and order expected by the fitted pipeline. Also, OneHotEncoder(handle_unknown="ignore") allows an unseen transaction category without crashing, but it does not teach the model what that new category means.