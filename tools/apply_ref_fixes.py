"""Apply verified bibliographic corrections to paper/references_status.md (one-off)."""
import re, sys
P = "paper/references_status.md"
FIX = {
 "Roy2011": ("Roy, Dubey, Gokhale (2011). Efficient Autoscaling in the Cloud Using Predictive Models for Workload Forecasting. *IEEE CLOUD 2011*, 500–507. DOI 10.1109/CLOUD.2011.42.", "A (Crossref)", ""),
 "Gong2010": ("Gong, Gu, Wilkes (2010). PRESS: PRedictive Elastic ReSource Scaling for Cloud Systems. *CNSM 2010*, 9–16. DOI 10.1109/CNSM.2010.5691343.", "A (Crossref)", ""),
 "Kumar2026": ("Kumar, Verma, Buyya (2026). Predictive Autoscaling in Cloud-Native and Federated Cloud-Edge Computing Environments: A Taxonomy and Future Directions. arXiv:2606.07046.", "A (arXiv)", "Preprint"),
 "Dang-Quang2021": ("Dang-Quang, Yoo (2021). Deep Learning-Based Autoscaling Using Bidirectional Long Short-Term Memory for Kubernetes. *Applied Sciences* 11(9):3835. DOI 10.3390/app11093835.", "A (Crossref)", ""),
 "Rzadca2020": ("Rzadca, Findeisen, Swiderski, Zych, Broniek, Kusmierek, Nowak, Strack, Witusowski, Hand, Wilkes (2020). Autopilot: Workload Autoscaling at Google. *EuroSys 2020*, Art. 16, 1–16. DOI 10.1145/3342195.3387524.", "A (Crossref)", "Author list confirmed; content claim under full-text check"),
 "Poppe2020": ("Poppe, Amuneke, Banda, De, Green, Knoertzer, et al. (2020). Seagull: An Infrastructure for Load Prediction and Optimized Resource Allocation. *PVLDB* 14(2):154–162. DOI 10.14778/3425879.3425886; arXiv:2009.12922.", "A (Crossref)", "26 authors; journal style may require the full list"),
 "Zhang2021": ("Zhang, Hua, Zhou, Suh, Delimitrou (2021). Sinan: ML-Based and QoS-Aware Resource Management for Cloud Microservices. *ASPLOS '21*, 167–181. DOI 10.1145/3445814.3446693.", "A (Crossref)", ""),
 "Wang2024": ("Wang, Li, Liang, Wu, Yan (2024). Autothrottle: A Practical Bi-Level Approach to Resource Management for SLO-Targeted Microservices. *NSDI '24*, 149–165; arXiv:2212.12180.", "A (web search, USENIX record)", ""),
 "Pozdniakova2024": ("Pozdniakova, Mažeika, Cholomskis (2024). SLA-Adaptive Threshold Adjustment for a Kubernetes Horizontal Pod Autoscaler. *Electronics* 13(7):1242. DOI 10.3390/electronics13071242.", "A (web search, MDPI)", "Content claim under full-text check"),
 "Databricks2018": ("Chockalingam, Liang, Das, Stephan (2018). Introducing Databricks Optimized Autoscaling on Apache Spark. Databricks blog, 2 May 2018.", "A (web search)", "Content claim under check"),
 "Ferguson2012": ("Ferguson, Bodík, Kandula, Boutin, Fonseca (2012). Jockey: Guaranteed Job Latency in Data Parallel Clusters. *EuroSys '12*, 99–112. DOI 10.1145/2168836.2168847.", "A (Crossref)", ""),
 "Venkataraman2016": ("Venkataraman, Yang, Franklin, Recht, Stoica (2016). Ernest: Efficient Performance Prediction for Large-Scale Advanced Analytics. *NSDI '16*, 363–378.", "A (web search, USENIX record)", "No DOI (USENIX)"),
 "Thamsen2017": ("Thamsen, Verbitskiy, Beilharz, Renner, Polze, Kao (2017). Ellis: Dynamically Scaling Distributed Dataflows to Meet Runtime Targets. *IEEE CloudCom 2017*, 146–153. DOI 10.1109/CloudCom.2017.37.", "A (Crossref)", ""),
 "Scheinert2021": ("Scheinert, Zhu, Thamsen, Geldenhuys, Will, Acker, Kao (2021). Enel: Context-Aware Dynamic Scaling of Distributed Dataflow Jobs using Graph Propagation. *IEEE IPCCC 2021*, 1–8. DOI 10.1109/IPCCC51483.2021.9679361; arXiv:2108.12211.", "A (Crossref)", ""),
 "Nguyen2013": ("Nguyen, Shen, Gu, Subbiah, Wilkes (2013). AGILE: Elastic Distributed Resource Scaling for Infrastructure-as-a-Service. *ICAC '13* (USENIX), 69–82.", "A (web search, USENIX record)", "No DOI (USENIX)"),
 "Qiu2020": ("Qiu, Banerjee, Jha, Kalbarczyk, Iyer (2020). FIRM: An Intelligent Fine-Grained Resource Management Framework for SLO-Oriented Microservices. *OSDI '20*, 805–825; arXiv:2008.08509.", "A (web search, USENIX record)", "No DOI (USENIX)"),
 "Flunkert2020": ("Flunkert, Rebjock, Castellon, Callot, Januschowski (2020). A Simple and Effective Predictive Resource Scaling Heuristic for Large-Scale Cloud Applications. arXiv:2008.01215.", "A (arXiv)", "No peer-reviewed venue found; cite as preprint"),
 "Mahmoudi2022": ("Mahmoudi, Khazaei (2022). Performance Modeling of Serverless Computing Platforms. *IEEE TCC* 10(4):2834–2847. DOI 10.1109/TCC.2020.3033373.", "A (Crossref)", ""),
 "Qian2022": ("Qian, Wen, Sun, Gu, Niu, Tang (2022). RobustScaler: QoS-Aware Autoscaling for Complex Workloads. *ICDE 2022*, 2762–2775. DOI 10.1109/ICDE53745.2022.00252; arXiv:2204.07197.", "A (Crossref)", "Table 1 entry under full-text check"),
 "Gibbs2021": ("Gibbs, Candès (2021). Adaptive Conformal Inference Under Distribution Shift. *NeurIPS 34*; arXiv:2106.00170.", "A (web search, NeurIPS proceedings)", ""),
 "Feldman2022": ("Feldman, Ringel, Bates, Romano (2023). Achieving Risk Control in Online Learning Settings. *TMLR*; arXiv:2205.09095.", "A (web search)", ""),
 "Lekeufack2023": ("Lekeufack, Angelopoulos, Bajcsy, Jordan, Malik (2024). Conformal Decision Theory: Safe Autonomous Decisions from Imperfect Predictions. *ICRA 2024*, 11668–11675. DOI 10.1109/ICRA57147.2024.10610041; arXiv:2310.05921.", "A (Crossref)", ""),
 "Zaffran2022": ("Zaffran, Dieuleveut, Féron, Goude, Josse (2022). Adaptive Conformal Predictions for Time Series. *ICML 2022*, PMLR 162:25834–25866; arXiv:2202.07282.", "A (web search, PMLR)", ""),
 "Bhatnagar2023": ("Bhatnagar, Wang, Xiong, Bai (2023). Improved Online Conformal Prediction via Strongly Adaptive Online Learning. *ICML 2023*, PMLR 202:2337–2363; arXiv:2302.07869.", "A (web search, PMLR)", ""),
 "Angelopoulos2024": ("Angelopoulos, Barber, Bates (2024). Online Conformal Prediction with Decaying Step Sizes. *ICML 2024*, PMLR 235:1616–1630; arXiv:2402.01139.", "A (web search, PMLR)", ""),
 "Angelopoulos2023": ("Angelopoulos, Candès, Tibshirani (2023). Conformal PID Control for Time Series Prediction. *NeurIPS 36*, 23047–23074. DOI 10.52202/075280-1000; arXiv:2307.16895.", "A (Crossref)", "'quantile tracking' term: check in text"),
 "Angelopoulos2022": ("Angelopoulos, Bates, Fisch, Lei, Schuster (2024). Conformal Risk Control. *ICLR 2024*; arXiv:2208.02814.", "A (web search, ICLR proceedings)", ""),
 "Gibbs2024": ("Gibbs, Candès (2024). Conformal Inference for Online Prediction with Arbitrary Distribution Shifts. *JMLR* 25(162):1–36; arXiv:2208.08401.", "A (web search, JMLR)", ""),
 "Binucci2025": ("Binucci, Simeone, Banelli (2025). Conformal Lyapunov Optimization: Optimal Resource Allocation Under Deterministic Reliability Constraints. *IEEE Trans. Signal Processing* 73:4521–4538. DOI 10.1109/TSP.2025.3619882; arXiv:2503.00486.", "A (Crossref)", "Application domain under full-text check"),
 "Majd2026": ("Majd, Cheng, Pahlevan (2025). Right-Sizing Recommendations (RSR): Cloud Workload Conformal Prediction for Virtual Machines in Data Center Operations. *IEEE/WIC WI-IAT 2025*, 224–232. DOI 10.1109/WI-IAT67162.2025.00037; arXiv:2607.24773.", "A (Crossref)", "Conference version precedes the arXiv posting"),
 "Luo2026": ("Luo, Peng, Zhang (2026). HARP: An Adaptive Hybrid Autoscaling Framework with Online Policy Arbitration for SLO-Aware Cloud-Native ML Inference. *International Journal of Advanced Engineering and Technology Research* 3(2):16–24. DOI 10.54097/8vyfba92.", "A (PDF read in full; DOI via Crossref)", "Journal indexing unknown"),
 "Shahrad2020": ("Shahrad, Fonseca, Goiri, Chaudhry, Batum, Cooke, Laureano, Tresness, Russinovich, Bianchini (2020). Serverless in the Wild: Characterizing and Optimizing the Serverless Workload at a Large Cloud Provider. *USENIX ATC '20*, 205–218; arXiv:2003.03423.", "A (arXiv; dataset page)", ""),
 "Stojkovic2025": ("Stojkovic, Zhang, Goiri, Torrellas, Choukse (2025). DynamoLLM: Designing LLM Inference Clusters for Performance and Energy Efficiency. *HPCA 2025*, 1348–1362. DOI 10.1109/HPCA61900.2025.00102; arXiv:2408.00741.", "A (Crossref)", ""),
}
lines = open(P, encoding="utf-8").read().split("\n")
seen = set()
for i, l in enumerate(lines):
    m = re.match(r"\| (\S+) \| (.*?) \| (.*?) \| (.*?) \|$", l)
    if not m or m.group(1) not in FIX: continue
    k, ref, st, note = m.groups()
    newref, newst, newnote = FIX[k]
    link = re.search(r" (\[link\]\(.*?\)|\[HPA\].*)$", ref)
    lines[i] = f"| {k} | {newref}{(' ' + link.group(1)) if link else ''} | {newst} | {newnote} |"
    seen.add(k)
missing = set(FIX) - seen
if missing: sys.exit(f"missing keys: {missing}")
open(P, "w", encoding="utf-8").write("\n".join(lines))
print("updated", len(seen))
