"""CPU PyTorch model. This module is loaded only on training or inference."""

import numpy as np
import torch
from torch import nn

HIDDEN = 32
BATCH = 128
PATIENCE = 5
SEED = 42


class WeatherLSTM(nn.Module):
    """Learn a joint correction to the persistence forecast in scaled coordinates."""

    def __init__(self):
        super().__init__()
        self.lstm = nn.LSTM(input_size=8, hidden_size=HIDDEN, batch_first=True)
        self.head = nn.Sequential(nn.Linear(HIDDEN + 8, 32), nn.SiLU(), nn.Linear(32, 2))
        # Before training, a zero correction exactly reproduces persistence.
        nn.init.zeros_(self.head[-1].weight)
        nn.init.zeros_(self.head[-1].bias)

    def forward(self, x):
        _, (hidden, _) = self.lstm(x)
        correction = self.head(torch.cat((hidden[-1], x[:, -1]), dim=-1))
        return x[:, -1, :2] + correction


def new_model():
    # These small batches run faster without many competing CPU threads in the GUI.
    torch.set_num_threads(1)
    with torch.random.fork_rng(devices=[]):
        torch.random.default_generator.manual_seed(SEED)
        return WeatherLSTM().cpu()


def check_cancel(cancel):
    if cancel is not None and cancel.is_set():
        raise InterruptedError("Đã dừng huấn luyện. Mô hình cũ được giữ nguyên.")


def fit(train, validation, epochs, progress, cancel):
    check_cancel(cancel)
    model = new_model()
    x, y = map(torch.from_numpy, train)
    vx, vy = map(torch.from_numpy, validation)
    optimizer = torch.optim.AdamW(model.parameters(), lr=0.003, weight_decay=0.001)
    loss_fn = nn.MSELoss()
    generator = torch.Generator().manual_seed(SEED)
    history, best_loss, best_epoch = [], float("inf"), 0
    for epoch in range(1, epochs + 1):
        model.train()
        train_loss = 0.0
        for batch in torch.randperm(len(x), generator=generator).split(BATCH):
            check_cancel(cancel)
            optimizer.zero_grad(set_to_none=True)
            loss = loss_fn(model(x[batch]), y[batch])
            loss.backward()
            nn.utils.clip_grad_norm_(model.parameters(), 1.0)
            optimizer.step()
            train_loss += loss.item() * len(batch)
        model.eval()
        with torch.inference_mode():
            val_loss = 0.0
            for xb, yb in zip(vx.split(BATCH), vy.split(BATCH)):
                check_cancel(cancel)
                val_loss += loss_fn(model(xb), yb).item() * len(xb)
        train_loss /= len(x)
        val_loss /= len(vx)
        if not np.isfinite([train_loss, val_loss]).all():
            raise ArithmeticError("Mất ổn định khi huấn luyện. Hãy kiểm tra dữ liệu.")
        history.append({"epoch": epoch, "loss": train_loss, "val_loss": val_loss})
        if val_loss < best_loss:
            best_loss, best_epoch = val_loss, epoch
            best = {name: value.detach().clone() for name, value in model.state_dict().items()}
        elif epoch - best_epoch == 2:
            for group in optimizer.param_groups:
                group["lr"] *= 0.5
        if progress is not None:
            progress(dict(history[-1], epochs=epochs))
        check_cancel(cancel)
        if epoch - best_epoch >= PATIENCE:
            break
    model.load_state_dict(best)
    return model, history, best_epoch


@torch.inference_mode()
def infer(model, inputs, scaler, cancel=None):
    model.eval()
    results = []
    for x in torch.from_numpy(inputs).split(BATCH):
        check_cancel(cancel)
        results.append(model(x).numpy())
    values = np.concatenate(results) * scaler["std"] + scaler["mean"]
    if not np.isfinite(values).all():
        raise ValueError("Mô hình sinh ra dự báo không hợp lệ.")
    values[:, 1] = np.clip(values[:, 1], 0, 100)
    return values
