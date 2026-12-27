# AI-Powered Technical Stock Analysis Dashboard

A read-only Streamlit research dashboard for stocks and cryptocurrencies. It shows historical bars, technical indicators, and local scenario research, not verified real-time quotes, price forecasts, or trading recommendations.

## Live Demo

Check out the live application at: [https://rvale92.github.io/AI_Technical_Analysis.py/](https://rvale92.github.io/AI_Technical_Analysis.py/)

## Features

- **Home**: Price and volume, technical overlays, reference bands and invalidation, RSI/MACD, and a provenance snapshot.
- **Scenario research**: Local walk-forward analysis with explicit friction assumptions, a majority baseline, fitted-class explanations, and optional raw JSON.
- **Data sources**: Yahoo Finance bars with unverified delay, or an offline OHLCV CSV. No orders or model API calls.

## Project Structure

```
AI_Technical_Analysis/
├── Home.py                    # Main dashboard and market details
├── AI_Technical_Analysis.py   # Compatible entry point; delegates to Home.py
├── backend/                   # Backend functionality
│   ├── data_loader.py         # Market data fetching with robust error handling
│   ├── ml_predictor.py        # Machine learning prediction engine
│   ├── indicators.py          # Technical indicators calculation
│   ├── utils.py               # Utility functions
│   └── ai_model.py            # AI model implementation
├── pages/                     # Streamlit multi-page components
│   └── 1_🤖_ML_Predictions.py    # Scenario research
├── frontend/                  # UI components
│   ├── components.py          # Reusable UI elements
│   └── layout.py              # Layout configuration
├── .streamlit/                # Streamlit configuration
├── static/                    # Static assets
├── requirements.txt           # Dependencies
└── README.md                  # Documentation
```

## Installation

1. Clone the repository:
```bash
git clone https://github.com/rvale92/AI_Technical_Analysis.py.git
cd AI_Technical_Analysis.py
```

2. Create a virtual environment (optional but recommended):
```bash
python -m venv venv
source venv/bin/activate  # On Windows: venv\Scripts\activate
```

3. Install dependencies:
```bash
pip install -r requirements.txt
```

## Usage

Run the Streamlit app:
```bash
streamlit run Home.py
```

The application will be available at http://localhost:8501

Use **Reference bands and invalidation** and **Market indicators and snapshot** on Home for the details previously on separate pages. Use **Scenario research** for the walk-forward model. The legacy performance backtest remains disabled.

## Technologies Used

- **Streamlit**: Interactive web application framework
- **Pandas/NumPy**: Data manipulation and analysis
- **yfinance**: Yahoo Finance market data API
- **Scikit-learn**: Machine learning algorithms
- **Plotly**: Interactive charts and visualizations

## Contributing

Contributions, issues, and feature requests are welcome! Feel free to check the [issues page](https://github.com/rvale92/AI_Technical_Analysis.py/issues).

## License

This project is [MIT](LICENSE) licensed.

## Acknowledgements

- [Yahoo Finance](https://finance.yahoo.com/) for market data
- [Streamlit](https://streamlit.io/) for the web application framework
- [Plotly](https://plotly.com/) for interactive visualizations 