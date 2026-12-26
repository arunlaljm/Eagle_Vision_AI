import pandas as pd

def split_dataset(x,y):
    data=x.copy()
    data["isFraud"]=y #result

    #sorting transactions by simulation time
    data=data.sort_values("step")

    #Get unique time steps
    steps=sorted(data["step"].unique())
    total_steps=len(steps)

    #calculate split boundaries
    train_end=int(total_steps*0.70)
    val_end=int(total_steps*0.85)
    train_steps=steps[:train_end]#75% of data
    val_steps=steps[train_end:val_end]#next 15% of data 
    test_steps=steps[val_end:]#next 15% of data

    #create seperate datasets
    train=data[data["step"].isin(train_steps)]
    val=data[data["step"].isin(val_steps)]
    test=data[data["step"].isin(test_steps)]

    #Seperating features and targets
    x_train=train.drop(columns=['isFraud'])
    y_train=train["isFraud"]
    x_val=val.drop(columns=['isFraud'])
    y_val=val["isFraud"]
    x_test=test.drop(columns=['isFraud'])
    y_test=test["isFraud"]

    return x_train,x_val,x_test,y_train,y_val,y_test

def display_split_summary(X_train, X_val, X_test,
                          y_train, y_val, y_test):
    """Display dataset split information."""

    print("\n--- DATASET SPLIT SUMMARY ---")

    print("Training shape:", X_train.shape)
    print("Validation shape:", X_val.shape)
    print("Testing shape:", X_test.shape)

    print("\nFraud distribution:")

    print("Training:", y_train.value_counts().to_dict())
    print("Validation:", y_val.value_counts().to_dict())
    print("Testing:", y_test.value_counts().to_dict())

    print("\nTime ranges:")

    print("Training:", X_train["step"].min(), "-", X_train["step"].max())
    print("Validation:", X_val["step"].min(), "-", X_val["step"].max())
    print("Testing:", X_test["step"].min(), "-", X_test["step"].max())