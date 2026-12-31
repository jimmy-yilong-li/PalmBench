<h1 align="center">PalmBench: A Comprehensive Benchmark of Compressed Large Language Models on Mobile Platforms</h1>

<p align="center">
  <strong>International Conference on Learning Representations (ICLR 2025)</strong>
</p>

<p align="center">
  Yilong Li<sup>1</sup>, Jingyu Liu<sup>1</sup>, Hao Zhang<sup>1</sup>, Badri Narayanan Murali Krishnan<sup>1</sup>,<br>
  Utkarsh Sharma<sup>1</sup>, Shuai Zhang<sup>2</sup>, Yijing Zeng<sup>1</sup>, Jayaram Raghuram<sup>1</sup>, Suman Banerjee<sup>1</sup>
</p>

<p align="center">
  <sup>1</sup>University of Wisconsin–Madison &nbsp; &nbsp; <sup>2</sup>Amazon Web Services AI
</p>

<p align="center">
  <a href="https://proceedings.iclr.cc/paper_files/paper/2025/file/a647405740b28a61311ac9cff28772e5-Paper-Conference.pdf">Paper</a> &nbsp;·&nbsp;
  <a href="https://proceedings.iclr.cc/paper_files/paper/2025/hash/a647405740b28a61311ac9cff28772e5-Abstract-Conference.html">ICLR Proceedings</a> &nbsp;·&nbsp;
  <a href="#published-results">Results</a> &nbsp;·&nbsp;
  <a href="#citation">BibTeX</a>
</p>

## News

**December 2026 · PalmBenchV2 is in development.** We plan to release it soon in a separate repository.

How fast can a language model respond on your phone? Does scrolling or video playback stutter while it runs?

<picture>
  <source media="(max-width: 740px)" srcset="assets/palmbench-v2-mobile.svg">
  <img src="assets/palmbench-v2.svg" alt="PalmBenchV2 design in progress. An agent plans a simulated user’s actions. Android and iOS phones replay them during inference. Model speed and interface responsiveness inform the next run.">
</picture>

We’re building a shared baseline for comparing models and runtimes on real phones. The diagram shows our current design, which will evolve as we test more devices, apps and workloads.

## PalmBench at ICLR 2025

The original PalmBench study examined how model compression affects resource use and answer quality on mobile and edge devices. We varied the model, quantization scheme, inference engine and hardware.

## Published results

The links below open the relevant pages of the conference paper. See [Section 4.1](https://proceedings.iclr.cc/paper_files/paper/2025/file/a647405740b28a61311ac9cff28772e5-Paper-Conference.pdf#page=6) for the experimental setup.

| Measurement | Where to find it |
|---|---|
| Memory use, CPU utilization and GPU utilization | [Figures 2–4](https://proceedings.iclr.cc/paper_files/paper/2025/file/a647405740b28a61311ac9cff28772e5-Paper-Conference.pdf#page=7) |
| GPU memory traffic and memory use across devices | [Figures 5–6](https://proceedings.iclr.cc/paper_files/paper/2025/file/a647405740b28a61311ac9cff28772e5-Paper-Conference.pdf#page=8) |
| Prefill and decoding throughput | [Figure 7](https://proceedings.iclr.cc/paper_files/paper/2025/file/a647405740b28a61311ac9cff28772e5-Paper-Conference.pdf#page=8) |
| Exact match, F1 and MT-Bench scores | [Figures 8–9](https://proceedings.iclr.cc/paper_files/paper/2025/file/a647405740b28a61311ac9cff28772e5-Paper-Conference.pdf#page=9) |
| Power consumption and temperature | [Table 3](https://proceedings.iclr.cc/paper_files/paper/2025/file/a647405740b28a61311ac9cff28772e5-Paper-Conference.pdf#page=10) |
| Hallucination and toxicity evaluation | [Section 4.7](https://proceedings.iclr.cc/paper_files/paper/2025/file/a647405740b28a61311ac9cff28772e5-Paper-Conference.pdf#page=10) |

## Research materials

- **Model evaluation** — [Exact-match questions and references](dataset/exact_match/), [MT-Bench judge prompts](dataset/mtbench/judge_prompts.jsonl) and [hallucination evaluation data](dataset/Hallucination/).
- **Android profiling** — [Trace collection instructions](agi_script/readme.txt), [Perfetto configuration](agi_script/config.pbtx) and [trace analysis script](agi_script/analysis.py).

To reproduce a measurement, match the model, runtime, device and workload to the experimental setup in the paper.

## V1 experiment automation

Use the [agent and command-line interface](automation/README.md) to list existing questions, check a local or phone-based inference server and repeat a first-turn prompt. With Python 3.11 or later, you can inspect the available question IDs without a phone.

```sh
python3 -m automation cases
```

Runs require an existing compatible server. The tool reports host round-trip time and server-reported token counts. These diagnostics are separate from the paper’s results and the planned V2 benchmark.

## Citation

If you use PalmBench in your research, please cite the conference paper.

```bibtex
@inproceedings{ICLR2025_a6474057,
  author    = {Li, Yilong and Liu, Jingyu and Zhang, Hao and
               Murali Krishnan, Badri Narayanan and Sharma, Utkarsh and Zhang, Shuai and
               Zeng, Yijing and Raghuram, Jayaram and Banerjee, Suman},
  booktitle = {International Conference on Learning Representations},
  editor    = {Y. Yue and A. Garg and N. Peng and F. Sha and R. Yu},
  pages     = {66434--66452},
  title     = {{PalmBench}: A Comprehensive Benchmark of Compressed Large Language Models on Mobile Platforms},
  url       = {https://proceedings.iclr.cc/paper_files/paper/2025/file/a647405740b28a61311ac9cff28772e5-Paper-Conference.pdf},
  volume    = {2025},
  year      = {2025}
}
```
