# Saleha Sovereign SLM: Google Colab & Kaggle Training Guide

Free cloud GPUs (Google Colab T4 / Kaggle 2x T4 or P100 with 16GB VRAM) provide:
1. **Zero Overheating**: Your local laptop GPU stays at idle temperatures (35-45 C) instead of 87 C.
2. **3x Faster Training**: 16GB VRAM allows `batch_size=2`, `gradient_accumulation_steps=4`, and `max_seq_len=512`.
3. **No Risk of Crashing or Thermal Throttling**.

---

## Option 1: Google Colab (Free T4 GPU - 15GB VRAM)

1. Open [Google Colab](https://colab.research.google.com/).
2. Click **File -> Upload notebook** and select `notebooks/saleha_colab_trainer.ipynb`.
3. Go to **Runtime -> Change runtime type** -> Select **T4 GPU** -> Click **Save**.
4. Run all cells sequentially (**Runtime -> Run all**).
5. The notebook will train the dataset batches, save checkpoints directly to your Google Drive, and zip the final adapter.
6. Download `saleha_qlora_adapter.zip` to your local machine and extract it into `models/saleha_qlora_adapter`.

---

## Option 2: Kaggle Notebooks (Free 30 Hours/Week - P100 / 2x T4 16GB VRAM)

1. Go to [Kaggle Code](https://www.kaggle.com/code).
2. Click **New Notebook**.
3. In the right-hand panel under **Settings**:
   - **Accelerator**: Choose **GPU T4 x2** or **GPU P100**.
   - **Internet**: Toggle **On**.
4. Upload `saleha_colab_trainer.ipynb` via **File -> Import Notebook**.
5. Click **Run All**.
6. When complete, download the output artifact from the `/kaggle/working/saleha_qlora_adapter.zip`.

---

## Bringing the Model Back to Local Ollama

Once you download `saleha_qlora_adapter.zip` on your laptop:
1. Extract into `models/saleha_qlora_adapter/`.
2. Run in terminal:
```bash
python scripts/register_ollama_adapter.py
```
3. Test inference instantly:
```bash
ollama run saleha-v2.6 "Write a high-performance Rust function for binary search."
```
