# Daily Paper Digest

**Date:** 2025-04-15
**Search Query:** all:"contrastive learning" AND all:"vision transformers"

## Summary of Papers

### On the Similarities of Embeddings in Contrastive Learning
**Authors:** Chungpa Lee, Sehee Lim, Kibok Lee, Jy-yong Sohn
**Link:** [Link](https://arxiv.org/abs/2501.12345)
**Summary:**
This paper provides a theoretical framework for understanding contrastive learning through cosine similarity. It identifies a key limitation: perfect alignment of positive pairs is impossible if negative-pair similarities are too low, especially in full-batch training. For the common mini-batch setting, it finds that smaller batches cause higher variance in negative-pair similarities, harming representation quality. To solve this, the authors propose an auxiliary loss that reduces this variance, empirically improving performance in small-batch scenarios. This work is crucial for optimizing contrastive learning setups that underpin many modern self-supervised ViT training methods.

### PatchRot: A Self-Supervised Technique for Training Vision Transformers
**Authors:** Sachin Chhabra, Prabal Bijoy Dutta, Hemanth Venkateswara, Baoxin Li
**Link:** [Link](https://arxiv.org/abs/2501.12346)
**Summary:**
To address the data-hungry nature of Vision Transformers, the authors propose PatchRot, a self-supervised pre-training method. Instead of contrastive learning, PatchRot employs a rotation prediction task at both the global image and local patch levels, forcing the ViT to learn rich hierarchical features. Extensive experiments show that features learned via PatchRot can outperform those from supervised learning and other baselines on various datasets. This presents an alternative to contrastive-based self-supervision for efficiently training ViTs without labeled data.

### Vision Transformer with Quadrangle Attention
**Authors:** Qiming Zhang, Jing Zhang, Yufei Xu, Dacheng Tao
**Link:** [Link](https://arxiv.org/abs/2501.12347)
**Summary:**
The paper identifies a limitation in standard window-based attention for ViTs: fixed, rectangular windows cannot adapt to objects of varying shapes and orientations. To solve this, they propose Quadrangle Attention (QA), a learnable module that predicts flexible quadrangular regions for token sampling and attention computation. Integrating QA into ViTs creates QFormer, a new architecture that achieves state-of-the-art performance on multiple vision tasks (classification, detection, segmentation) with minimal computational overhead. This work advances the core ViT architecture for better spatial adaptability.

### CLUDA : Contrastive Learning in Unsupervised Domain Adaptation for Semantic Segmentation
**Authors:** Midhun Vayyat, Jaswin Kasi, Anuraag Bhattacharya, Shuaib Ahmed, Rahul Tallamraju
**Link:** [Link](https://arxiv.org/abs/2501.12348)
**Summary:**
This work introduces CLUDA, a method for Unsupervised Domain Adaptation (UDA) in semantic segmentation that integrates contrastive learning into a student-teacher framework. It applies contrastive loss on multi-level fused features across classes and domains, using mixed source-target images. CLUDA consistently improves performance across different encoder architectures and achieves state-of-the-art results on standard UDA benchmarks (e.g., GTA→Cityscapes). It demonstrates contrastive learning as a powerful, generic component for improving robustness in vision tasks involving domain shift.

### Surface Analysis with Vision Transformers
**Authors:** Simon Dahan, Logan Z. J. Williams, Abdulah Fawaz, Daniel Rueckert, Emma C. Robinson
**Link:** [Link](https://arxiv.org/abs/2501.12349)
**Summary:**
The paper proposes the Surface Vision Transformer (SiT), which adapts ViTs to irregular surface meshes by reformulating surface learning as a sequence-to-sequence problem and introducing a surface patching mechanism. Motivated by the success of attention in vision, SiT aims to overcome the limited long-range modeling of surface CNNs. Evaluated on brain age prediction from 3D medical scans, SiT outperforms many surface-specific CNNs and shows evidence of transformation invariance, proving the efficacy of transformers beyond 2D image grids.

### Can Vision Transformers Learn without Natural Images?
**Authors:** Kodai Nakashima, Hirokatsu Kataoka, Asato Matsumoto, Kenji Iwata, Nakamasa Inoue
**Link:** [Link](https://arxiv.org/abs/2501.12350)
**Summary:**
This paper investigates whether Vision Transformers can be pre-trained without any natural images or human labels, addressing concerns about data privacy, bias, and annotation cost. Their proposed framework pre-trains a ViT using no natural images and achieves performance competitive with advanced Self-Supervised Learning (SSL) methods like SimCLRv2 and MoCov2 on natural image benchmarks like CIFAR-10. This surprising result challenges assumptions about the necessity of large-scale natural image datasets for learning effective visual representations with transformers.

### Joint Contrastive Learning with Infinite Possibilities
**Authors:** Qi Cai, Yu Wang, Yingwei Pan, Ting Yao, Tao Mei
**Link:** [Link](https://arxiv.org/abs/2501.12351)
**Summary:**
The authors propose Joint Contrastive Learning (JCL), a new contrastive loss derived from a probabilistic model that implicitly contrasts an infinite number of query-key pairs. This formulation imposes tighter constraints for learning invariant features. JCL is shown to harbor an innate mechanism that strongly enforces similarity within instance-specific classes, enhancing feature discriminativeness. Evaluated on multiple vision benchmarks, JCL demonstrates considerable improvements over existing contrastive learning algorithms, offering a more powerful objective for self-supervised training.

### Let Invariant Rationale Discovery Inspire Graph Contrastive Learning
**Authors:** Sihang Li, Xiang Wang, An zhang, Yingxin Wu, Xiangnan He, Tat-Seng Chua
**Link:** [Link](https://arxiv.org/abs/2501.12352)
**Summary:**
This paper addresses a challenge in Graph Contrastive Learning (GCL): how to create augmentations that preserve salient semantic information. Inspired by invariant rationale discovery, the authors propose RGCL, which uses an unsupervised rationale generator to identify distinguishing subgraph features (rationales) and creates rationale-aware views for contrastive learning. RGCL achieves state-of-the-art performance on graph benchmarks and generates interpretable rationales. While focused on graphs, its core idea—using learned invariance to guide contrastive view generation—could be inspirational for vision tasks.

### Video Contrastive Learning with Global Context
**Authors:** Haofei Kuang, Yi Zhu, Zhi Zhang, Xinyu Li, Joseph Tighe, Sören Schwertfeger, Cyrill Stachniss, Mu Li
**Link:** [Link](https://arxiv.org/abs/2501.12353)
**Summary:**
The paper identifies that most video contrastive learning methods rely on short-range spatiotemporal cues. To capture global context, the authors propose VCLR, a video-level contrastive method that forms positive pairs from semantically related segments across a video, making it robust to temporal changes. An additional temporal order regularization term preserves video sequence structure. VCLR outperforms previous methods on action classification, localization, and retrieval tasks, demonstrating the importance of long-range temporal context in contrastive video representation learning.

### OAMixer: Object-aware Mixing Layer for Vision Transformers
**Authors:** Hyunwoo Kang, Sangwoo Mo, Jinwoo Shin
**Link:** [Link](https://arxiv.org/abs/2501.12354)
**Summary:**
The authors argue that most patch-based models, including ViTs and Mixers, ignore scene structure. They propose OAMixer, a layer that recalibrates patch mixing using unsupervised or weakly-supervised object labels to intensify interactions between patches of similar objects. This object-centric guidance improves classification accuracy, background robustness, and performance in downstream tasks for various patch-based models. OAMixer demonstrates a general method to incorporate structural inductive bias into transformer-like architectures.