<picture>
  <source media="(max-width: 1011px)" srcset="https://raw.githubusercontent.com/FuricBond/FuricBond/main/assets/banner-phone.svg">
  <img src="https://raw.githubusercontent.com/FuricBond/FuricBond/main/assets/banner.svg" width="100%" alt="Vidal Deo: ML Engineer, MLOps Builder and Full-stack Dev. A small robot hops across my real GitHub contribution grid for the last six months.">
</picture>

I'm a third-year AI & Data Science student at VIT Pune. I train ML models and build the APIs, pipelines and web apps around them.<br>
**I'm open to ML, MLOps and full-stack internships.**

[LinkedIn](https://www.linkedin.com/in/vidaldeo/) | [Email](mailto:vidaldeo2006@gmail.com)

<!--
Portfolio and résumé: add these links once they open without a login.
Portfolio: https://
Résumé: https://
-->

## Selected work

### [ResearchConnect AI](https://github.com/FuricBond/Research-Connect-AI)

Solo project. [Live demo](https://research-connect-ai.vercel.app) | [Code](https://github.com/FuricBond/Research-Connect-AI)

Problem: deciding where to publish, what to read and which venues to trust means checking many separate sites.

- Search that combines keywords with meaning.
- A reason shown for every result.
- A venue risk check that says so when there isn't enough evidence.

**About 55,000 papers** in the full collection. The live demo searches a smaller subset.<br>
Stack: Next.js, FastAPI, PostgreSQL + pgvector, Docker

<a href="https://research-connect-ai.vercel.app"><img src="assets/research-connect-ai.webp" width="100%" alt="ResearchConnect AI: search results for graph neural networks, with a panel that explains why the top paper ranks first"></a>

### [Smart Agriculture AI](https://github.com/FuricBond/smart-agriculture-ai-system)

I built the full system. [Code](https://github.com/FuricBond/smart-agriculture-ai-system)

Problem: farmers often get expert advice too late.

- Three models behind one API.
- Leaf disease detection, with heatmaps that show what the model looked at.
- Crop recommendation and yield forecasting.

**94.59%** validation accuracy for leaf disease detection.<br>
Stack: PyTorch, scikit-learn, XGBoost, FastAPI, React, Gemini

### [Breast Cancer Prediction on AWS SageMaker](https://github.com/FuricBond/assignment-9-aws-sagemaker)

Final project for my MLOps course. [Code](https://github.com/FuricBond/assignment-9-aws-sagemaker)

Problem: a trained model is only useful when other apps can call it safely and someone can see when it fails.

- Trained a Random Forest in SageMaker on the Wisconsin breast cancer data and compared two settings.
- Served it from a real-time endpoint through Lambda and API Gateway, with IAM sign-in and request limits.
- Added a CloudWatch alarm for server errors, and a clean-up step so nothing keeps running.

**95.61%** test accuracy on 114 held-out samples. Coursework, not a medical tool.<br>
Stack: AWS SageMaker, Lambda, API Gateway, CloudWatch, scikit-learn

## MLOps toolkit

These are coursework repos from my MLOps course, in the order a model moves through its life.

| Stage | Tool | Repo |
|---|---|---|
| Version the data | DVC | [MLAO-Assignment1-DVC](https://github.com/FuricBond/MLAO-Assignment1-DVC) |
| Automate the pipeline | Airflow | [Airflow_Workflow_Automation_MLAO](https://github.com/FuricBond/Airflow_Workflow_Automation_MLAO) |
| Track experiments | MLflow | [MLflow_Hotel_Booking_Cancellation](https://github.com/FuricBond/MLflow_Hotel_Booking_Cancellation) |
| Deploy | AWS SageMaker, Lambda | [assignment-9-aws-sagemaker](https://github.com/FuricBond/assignment-9-aws-sagemaker) |
| Test and ship | GitHub Actions | [mlops-cicd](https://github.com/FuricBond/mlops-cicd) |
| Monitor | Prometheus, Grafana | [mlops-monitoring](https://github.com/FuricBond/mlops-monitoring) |

## Certificates

[IBM DevOps and Software Engineering Professional Certificate](https://coursera.org/verify/professional-cert/ZOHM6KWRU48J) (Coursera, 2026)<br>
NVIDIA Deep Learning Institute: Getting Started with Deep Learning; Building Transformer-Based NLP Applications; Prompt Engineering with LLaMA; Anomaly Detection for Time Series Data

## Contact

Email: [vidaldeo2006@gmail.com](mailto:vidaldeo2006@gmail.com)<br>
Phone: +91 78238 85515<br>
LinkedIn: [linkedin.com/in/vidaldeo](https://www.linkedin.com/in/vidaldeo/)

<!--
The banner is rebuilt once a day by .github/workflows/update-banner.yml from my real contribution calendar.
Its text uses Space Grotesk and JetBrains Mono, both under the SIL Open Font License 1.1;
the licence texts are stored in assets/glyphs.json.
The ResearchConnect AI screenshot comes from that repo's design audit (docs/design/audit).
-->
