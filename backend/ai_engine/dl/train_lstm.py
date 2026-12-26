
import torch
import torch.nn as nn
from torch.utils.data import DataLoader, TensorDataset

from ai_engine.dl.lstm_autoencoder import LSTMAutoencoder


def train_lstm_autoencoder(
    sequences,
    epochs=20,
    batch_size=256,
    learning_rate=0.001
):
    device = torch.device(
        "cuda" if torch.cuda.is_available() else "cpu"
    )

    print("Training device:", device)

    # Convert NumPy sequences into PyTorch tensors
    X_train = torch.tensor(
        sequences,
        dtype=torch.float32
    )

    dataset = TensorDataset(X_train)

    loader = DataLoader(
        dataset,
        batch_size=batch_size,
        shuffle=True,
        pin_memory=(device.type == "cuda")
    )

    model = LSTMAutoencoder(
        input_features=sequences.shape[2],
        hidden_size=64,
        latent_size=32
    ).to(device)

    criterion = nn.MSELoss()

    optimizer = torch.optim.Adam(
        model.parameters(),
        lr=learning_rate
    )

    for epoch in range(epochs):

        model.train()
        total_loss = 0.0

        for (batch,) in loader:

            batch = batch.to(device)

            optimizer.zero_grad()

            reconstructed = model(batch)

            loss = criterion(reconstructed, batch)

            loss.backward()

            optimizer.step()

            total_loss += loss.item() * batch.size(0)

        average_loss = total_loss / len(dataset)

        print(
            f"Epoch [{epoch + 1}/{epochs}] "
            f"Loss: {average_loss:.6f}"
        )

    print("\nLSTM Autoencoder training completed!")

    return model
