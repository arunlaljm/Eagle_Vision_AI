
import _bootstrap
import torch

from ai_engine.dl.lstm_autoencoder import LSTMAutoencoder


def main():

    device = torch.device(
        "cuda" if torch.cuda.is_available() else "cpu"
    )

    print("Selected device:", device)

    if torch.cuda.is_available():
        print("GPU:", torch.cuda.get_device_name(0))

    model = LSTMAutoencoder(
        input_features=5,
        hidden_size=64,
        latent_size=32
    ).to(device)

    # Test input: 8 sequences, 10 time steps, 5 features
    sample = torch.randn(8, 10, 5).to(device)

    output = model(sample)

    print("\nInput shape:", sample.shape)
    print("Output shape:", output.shape)

    assert output.shape == sample.shape

    print("\nLSTM Autoencoder model test passed!")


if __name__ == "__main__":
    main()
