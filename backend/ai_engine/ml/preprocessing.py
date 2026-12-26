import pandas as pd
import numpy as np
from sklearn.compose import ColumnTransformer 
from sklearn.pipeline import Pipeline 
from sklearn.preprocessing import OneHotEncoder,StandardScaler
from sklearn.impute import SimpleImputer
import joblib
import os

# 1. Load Dataset
def load_dataset(file_path):

    df = pd.read_csv(file_path)

    print("Data Loaded Successfully")
    print(f"Number of rows: {df.shape[0]}")
    print(f"Number of columns: {df.shape[1]}")

    return df


# 2. Clean Dataset
def clean_dataset(df):

    # Work on a copy
    df1 = df.copy()

    # Check duplicates
    duplicates = df1.duplicated().sum()
    print("\nDuplicate count:", duplicates)

    # Check missing values
    missing = df1.isnull().sum()

    print("\nMissing values:")
    print(missing[missing > 0])

    # Validate fraud labels
    valid_labels = df1["isFraud"].isin([0, 1])

    print("\nInvalid fraud labels:", (~valid_labels).sum())

    # Keep only valid fraud labels
    df1 = df1[valid_labels].copy()

    # Convert fraud labels to integer
    df1["isFraud"] = df1["isFraud"].astype(int)

    print("\nDataset cleaning completed!")

    return df1


def build_preprocessor(x_train):#identifies numerical and categorical columns
    """Build numerical and Categorical preprocessing pipelines."""
    #identifying column types using training data
    numerical_columns=x_train.select_dtypes(
        include=["int64","float64"]
    ).columns.tolist()

    categorical_columns=x_train.select_dtypes(
        include=["object","category"]
    ).columns.tolist()

    print(f"Numerical Colums : {numerical_columns}\nCetegorical Columns : {categorical_columns}")
    #numerical preprocessing
    numerical_pipeline=Pipeline([
        ("imputer",SimpleImputer(strategy="median")),
        ("scaler",StandardScaler())
    ])

     # Categorical preprocessing
    categorical_pipeline = Pipeline([
        ("imputer", SimpleImputer(strategy="most_frequent")),
        ("encoder", OneHotEncoder(handle_unknown="ignore"))
    ])

 # Combine both pipelines
    preprocessor = ColumnTransformer([
        ("numerical", numerical_pipeline, numerical_columns),
        ("categorical", categorical_pipeline, categorical_columns)
    ])

    return preprocessor


def fit_preprocessor(preprocessor, X_train): #Learn median, scaling values and category mappings from training data
    """Learn preprocessing parameters from training data."""

    X_train_processed = preprocessor.fit_transform(X_train)

    print("\nPreprocessor fitted successfully!")

    return X_train_processed


def transform_features(preprocessor, X): #Applies the learned transformation to other datasets
    """Transform validation or test data using fitted pipeline."""

    X_processed = preprocessor.transform(X)

    return X_processed


def save_preprocessor(preprocessor, file_path): #saves the fitted pipeline for future use
    """Save the fitted preprocessing pipeline."""

    os.makedirs(os.path.dirname(file_path), exist_ok=True)

    joblib.dump(preprocessor, file_path)

    print("\nPreprocessor saved successfully!")
    print("Location:", file_path)








