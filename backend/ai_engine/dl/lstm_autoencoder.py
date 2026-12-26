
import torch
import torch.nn as nn


class LSTMAutoencoder(nn.Module):

    def __init__(
        self,
        input_features=5,
        hidden_size=64,
        latent_size=32
    ):
        super().__init__()

        # Encoder
        self.encoder = nn.LSTM(
            input_size=input_features,
            hidden_size=hidden_size,
            batch_first=True
        )

        self.encoder_projection = nn.Linear(
            hidden_size,
            latent_size
        )

        # Decoder
        self.decoder_projection = nn.Linear(
            latent_size,
            hidden_size
        )

        self.decoder = nn.LSTM(
            input_size=hidden_size,
            hidden_size=hidden_size,
            batch_first=True
        )

        self.output_layer = nn.Linear(
            hidden_size,
            input_features
        )

    def forward(self, x):

        # Encode input sequence
        _, (hidden, _) = self.encoder(x)

        # Create compressed representation
        latent = self.encoder_projection(hidden[-1])

        # Expand representation across time steps
        decoder_input = self.decoder_projection(latent)

        decoder_input = decoder_input.unsqueeze(1).repeat(
            1,
            x.size(1),
            1
        )

        # Reconstruct sequence
        decoded, _ = self.decoder(decoder_input)

        reconstructed = self.output_layer(decoded)

        return reconstructed
