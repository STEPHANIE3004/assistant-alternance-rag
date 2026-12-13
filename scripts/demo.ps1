# Lance la démonstration sur les offres fictives : l'API (port 8000), puis l'interface (port 8501).
# Usage, depuis le dossier du projet :  powershell -ExecutionPolicy Bypass -File scripts\demo.ps1
# Fermer la fenêtre de l'API et faire Ctrl+C ici pour tout arrêter.

$racine = Split-Path -Parent $PSScriptRoot
$python = Join-Path $racine ".venv\Scripts\python.exe"

# Index des 19 offres fictives : construit en quelques secondes s'il n'existe pas encore.
& $python (Join-Path $racine "scripts\indexer.py") --source (Join-Path $racine "data\exemple\offres.json") --index (Join-Path $racine "data\chroma_exemple")

# L'API tourne dans sa propre fenêtre, l'interface dans celle-ci.
Start-Process $python -ArgumentList "`"$(Join-Path $racine 'scripts\lancer_api.py')`" --index `"$(Join-Path $racine 'data\chroma_exemple')`"" -WorkingDirectory $racine
Write-Host "API en cours de démarrage sur http://localhost:8000 (le modèle met quelques secondes à charger)..."
# 127.0.0.1 : l'interface n'est visible que depuis cet ordinateur, pas depuis le réseau local.
& $python -m streamlit run (Join-Path $racine "interface.py") --server.port 8501 --server.address 127.0.0.1
