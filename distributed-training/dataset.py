"""
PyTorch Dataset wrapping a Hugging Face datasets split.

Loads ``data_path`` via ``datasets.load_dataset``, concatenates the ``text`` and
``textbook`` fields, tokenizes with tiktoken GPT-2 encoding, and pads/truncates
to a fixed sequence length. Returns causal-LM input/labels (next-token).
"""

from typing import Optional

import torch
from torch.utils.data import Dataset
import tiktoken
import datasets


class TextDataset(Dataset):
    def __init__(
        self,
        data_path: str,
        split: str = 'train',
        max_length: int = 1024,
        pad_token_id: Optional[int] = None,
        add_eot: bool = True,
        ignore_index: int = -1,
    ):
        """
        Args:
            data_path: Hugging Face dataset name or local path for load_dataset.
            split: Dataset split name (e.g. 'train', 'test').
            max_length: Length of input_ids / labels after padding/truncation.
            pad_token_id: Token id used for padding. Defaults to GPT-2 EOT (50256).
            add_eot: If True, append the end-of-text token before padding.
            ignore_index: Label value for padded positions (matches GPT loss).
        """
        self.max_length = max_length
        self.enc = tiktoken.get_encoding("gpt2")
        self.pad_token_id = pad_token_id if pad_token_id is not None else self.enc.eot_token
        self.add_eot = add_eot
        self.ignore_index = ignore_index

        self.examples = []
        ds = datasets.load_dataset(data_path, split=split)
        for item in ds:
            self.examples.append(item["text"])
            self.examples.append(item['textbook'])

    def __len__(self) -> int:
        return len(self.examples)

    def __getitem__(self, idx: int) -> dict:
        text = self.examples[idx]
        ids = self.enc.encode_ordinary(text)
        if self.add_eot:
            ids.append(self.enc.eot_token)

        # need max_length + 1 tokens to form shifted input / labels of length max_length
        ids = ids[: self.max_length + 1]
        n = len(ids)  # number of real tokens before padding
        if n < self.max_length + 1:
            ids = ids + [self.pad_token_id] * (self.max_length + 1 - n)

        # x = ids[:-1], y = ids[1:]  (same as nanoGPT get_batch)
        input_ids = torch.tensor(ids[:-1], dtype=torch.long)
        labels = torch.tensor(ids[1:], dtype=torch.long)

        # only supervise positions that predict a real next token (i < n - 1)
        labels[n - 1 :] = self.ignore_index

        attention_mask = torch.zeros(self.max_length, dtype=torch.long)
        attention_mask[: min(n, self.max_length)] = 1

        return {
            "input_ids": input_ids,
            "labels": labels,
            "attention_mask": attention_mask,
        }
