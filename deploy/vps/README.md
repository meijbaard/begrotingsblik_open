# Op een eigen server

Zo zet je de site op een VPS, met https en een eigen adres per gemeente:
`woudenberg.begrotingsblik.nl`, `soest.begrotingsblik.nl`, enzovoort. Het voorbeeld
is een VPS en een domein bij TransIP. Vervang `begrotingsblik.nl` door je eigen
domein.

Waarom een VPS en geen gewone webhosting: er zijn ruim 340 adressen nodig. Op een
VPS dekken één DNS-regel (`*`) en één certificaat ze allemaal, en een nieuwe of
gefuseerde gemeente vraagt niets extra's.

## 1. De server

Neem een VPS met Ubuntu 24.04 of 26.04 en minstens **2 GB geheugen**: het bouwen van de site
gebruikt ongeveer 650 MB. Laat alleen de poorten 22, 80 en 443 open en log in met
een SSH-sleutel. Installeer Docker met de compose-plugin volgens
<https://docs.docker.com/engine/install/ubuntu/>.

```bash
git clone https://github.com/meijbaard/begrotingsblik_open.git
```

```bash
cd begrotingsblik_open/deploy/vps && cp .env.example .env && mkdir -m 700 geheim cert
```

Docker werkt op een server alleen met `sudo`. Daarom staat dat hieronder overal voor. Zet je
gebruiker liever niet in de groep `docker`: dat geeft hem alle rechten op de server, zonder
wachtwoord. Alleen `git` gebruik je zonder `sudo`.

## 2. De sleutel voor het certificaat

Let's Encrypt geeft een certificaat voor alle subdomeinen alleen als je via de DNS
bewijst dat het domein van jou is. Dat gaat automatisch met de API van TransIP.

1. Zet in het controlepaneel van TransIP de API aan en maak een sleutelpaar.
2. Laat de sleutel **alleen vanaf het IP-adres van de VPS** werken. De sleutel geeft
   toegang tot je hele TransIP-account, dus ook tot je andere domeinen.
3. Zet de sleutel in `geheim/transip.key` en scherm hem af:

```bash
chmod 600 geheim/transip.key .env
```

4. Vul in `.env` je domein, je accountnaam en een mailadres in.

`.env`, `geheim/` en `cert/` staan in `.gitignore`. Zet ze nooit in de repo.

## 3. Certificaat en site

Het certificaat kun je aanvragen voordat het domein naar de server wijst:

```bash
sudo ./vernieuw.sh
```

Start daarna de site:

```bash
sudo docker compose up -d --build
```

Test haar vóór de overstap. Vervang `203.0.113.10` door het IP-adres van de VPS:

```bash
curl -I --resolve soest.begrotingsblik.nl:443:203.0.113.10 https://soest.begrotingsblik.nl/
```

## 4. DNS omzetten

Zet bij het domein deze regels, met het IPv4-adres van de VPS achter `A` en, als
je het gebruikt, het IPv6-adres achter `AAAA`:

| Naam | Type | Waarde |
|---|---|---|
| `@` | A / AAAA | adres van de VPS |
| `*` | A / AAAA | adres van de VPS |

Een regel met een eigen naam gaat vóór `*`. Staat er nog een oude regel voor
`woudenberg` of `www`, dan blijft dat adres naar de oude server wijzen tot je die
regel weghaalt. Laat regels voor mail (MX, SPF, DKIM) staan.

**Draait er op hetzelfde domein nog een site met een inlog?** Controleer dan eerst
haar cookies. Een cookie met `Domain=.begrotingsblik.nl` stuurt de browser naar elk
subdomein, dus ook naar deze server. Geef die site een ander domein, of een cookie
zonder `Domain`.

## 5. Bijhouden

Het certificaat verlengt zichzelf met een dagelijkse regel in de crontab
(`sudo crontab -e`), met het juiste pad ervoor:

```
17 4 * * * /pad/naar/begrotingsblik_open/deploy/vps/vernieuw.sh
```

Een nieuwe versie van de site of de cijfers:

```bash
sudo ./bijwerken.sh
```

Dat haalt de nieuwste versie op en bouwt haar terwijl de site blijft draaien. Alleen rond
de wissel zien bezoekers de melding "We werken de site bij". Mislukt het bouwen, dan blijft
de oude versie staan. Mislukt de wissel, dan blijft de melding staan en zegt het script waarom.

Zelf de melding aan- of uitzetten, bijvoorbeeld bij werk aan de server:

```bash
sudo ./onderhoud.sh aan
```

```bash
sudo ./onderhoud.sh uit
```

De melding geldt voor alle gemeenten tegelijk. Pagina's geven dan een 503, zodat
zoekmachines later terugkomen. Wie de site al open heeft, kan doorlezen. Terwijl Docker de
container vervangt, of als hij stilstaat, is er een paar seconden helemaal geen antwoord:
de melding komt van diezelfde webserver.

De webserver houdt een toegangslog bij met IP-adressen. Docker bewaart daarvan
hooguit 30 MB; oudere regels vervallen.

## 6. Bezoeken tellen (mag, hoeft niet)

De site telt standaard niets. Heb je een eigen [Umami](https://umami.is), zet dan in
`.env` het adres van het script (`STATISTIEK_SCRIPT`) en het id van de website
(`STATISTIEK_ID`), en bouw opnieuw. De pagina Over legt dan uit wat er geteld wordt.
Lees die tekst na: ze gaat uit van een Umami die de bezoekerscode elke dag ververst
(`SALT_ROTATION: day`).

## 7. Aanvallers blokkeren (mag, hoeft niet)

`beveiliging/` blokkeert IP-adressen voordat ze de site of SSH bereiken:

- **de lijst van [AbuseIPDB](https://www.abuseipdb.com)**, met adressen die elders al
  aanvallen, elke nacht ververst. Hiervoor heb je een gratis sleutel nodig;
- **Fail2Ban**, voor wie op deze server SSH probeert te kraken of naar `.env`,
  `wp-login` en databasedumps zoekt. Dat levert een blokkade van een dag op. Met
  `ABUSEIPDB_MELDEN=ja` meld je die adressen ook bij AbuseIPDB.

```bash
sudo ./beveiliging/installeer.sh
```

Vul daarna de sleutel en je eigen adres in, en draai het script nog een keer:

```bash
sudo nano /etc/begrotingsblik/beveiliging.env
```

Een rapport met de geblokkeerde adressen, een overzicht per land, en de stand van
firewall, SSH, certificaat, updates en schijf:

```bash
sudo check-security.sh
```

Die controle draait ook elk uur, en je ziet de laatste uitkomst als je inlogt. Zet het adres van een push-monitor van
[Uptime Kuma](https://uptime.kuma.pet) in hetzelfde bestand
(`UPTIME_KUMA_PUSH_URL`) en je krijgt bericht als er iets niet klopt, of als de
server niets meer laat horen. Neem in Uptime Kuma een interval van 2 uur.

Een adres vrijgeven dat Fail2Ban heeft geblokkeerd:

```bash
sudo fail2ban-client unban 203.0.113.10
```

Sluit je jezelf buiten, dan kom je er nog in via de console van je VPS-aanbieder.

## 8. Andere sites op dezelfde server (mag, hoeft niet)

Poort 80 en 443 zijn van deze webserver. Een andere site zet je erachter zonder een
tweede proxy en zonder iets in deze repo te veranderen. Zet in `.env`:

```
COMPOSE_FILE=compose.yml:compose.andere-sites.yml
ANDERE_SITES=/opt/andere-sites/nginx
```

Maak die map aan en start de webserver opnieuw. De site is dan een paar seconden weg:

```bash
sudo mkdir -p /opt/andere-sites/nginx && sudo docker compose up -d
```

- Elk bestand `*.conf` in die map is een site, met eigen `server`-blokken. In de container
  heet de map `/etc/nginx/andere-sites`; zet het certificaat er ook in.
- Hang de container van de site aan het netwerk `andere-sites`, zonder `ports`. Dat netwerk
  heeft geen weg naar buiten.
- Gebruik in `proxy_pass` een variabele en `resolver 127.0.0.11`. Dan kost een container die
  stilstaat alleen die ene site.
- Klopt een bestand niet, dan start de webserver zonder dat bestand. `sudo docker compose logs web`
  zegt waarom.

Een wijziging inlezen zonder onderbreking:

```bash
sudo docker compose exec web /docker-entrypoint.d/90-andere-sites.sh herlaad
```

De IP-blokkade uit stap 7 geldt ook voor die sites, en wie daar naar `.env` of `wp-login`
zoekt wordt geblokkeerd voor de hele server. Heeft zo'n site zelf adressen met `/wp-` of
`.php`, geef haar dan een eigen `access_log`. Wil je dat `check-security.sh` ook de andere
sites nakijkt, zet dan een uitvoerbaar script in `/etc/begrotingsblik/controles.d/`: mislukt
het, dan is de laatste regel de melding.
