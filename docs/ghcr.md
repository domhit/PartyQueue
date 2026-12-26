# GHCR und Releases

Image: `ghcr.io/domhit/partyqueue`. Der Workflow baut bei Push auf `develop` ein Entwicklungsimage und bei Tags wie `v5.1.0` eine stabile, versionierte Veröffentlichung (nach erfolgreichem Testjob). Für Stable in `docker-compose.ghcr.yml` statt `:develop` den Tag `:5.1.0` verwenden. `main` und der annotierte Tag `v5.1.0` sollten denselben geprüften Release-Commit referenzieren. GitHub Actions prüft Python/JavaScript, pytest und Docker-Build vor dem Push. Der laufende Party-Container wird dadurch nicht automatisch aktualisiert.
