"""Build French PDF/HTML report, SVG figures, slides and a clean submission zip.

The report reads actual artifacts; no fabricated measurements or screenshots.
"""
import html
import json
import platform
import statistics
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'vendor'))
sys.path.insert(0, str(ROOT))
from airport.scheduler import BASE, Task, response_time

OUT = ROOT/'livrables'
OUT.mkdir(exist_ok=True)
ART = ROOT/'artifacts'
REPORT_PDF = 'Rapport_AI_Smart_Airport_Membres.pdf'
AUTHORS = (
    'Yassine Youssfi',
    'Hatem El Ayeb',
    'Mohamed Rayen Mbarki',
    'Abderrahmen Zitouni',
    'Mohamed Hedi Zadem',
    'Yessin Allouch',
)


def read(name):
    return json.loads((ART/name).read_text(encoding='utf-8'))


def gantt_svg(result, title):
    colors={'Safety':'#dc5065','Flow':'#26a596','AI':'#607be8','idle':'#e6eaf0'}
    labels=list(dict.fromkeys(s['task'] for s in result['timeline']))
    width, left, scale = 1050, 115, 4.4
    height=85+len(labels)*36
    parts=[f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" role="img" aria-label="{html.escape(title)}">',
           f'<rect width="{width}" height="{height}" fill="white"/>',
           f'<text x="15" y="24" font-family="sans-serif" font-size="17" fill="#18304d">{html.escape(title)}</text>']
    for i,label in enumerate(labels):
        y=45+i*36
        parts.append(f'<text x="8" y="{y+17}" font-family="sans-serif" font-size="12">{html.escape(label)}</text>')
        for seg in result['timeline']:
            if seg['task']==label:
                color=colors.get(label,'#bf8c37')
                parts.append(f'<rect x="{left+seg["start"]*scale}" y="{y}" width="{(seg["end"]-seg["start"])*scale}" height="24" rx="2" fill="{color}"/>')
    for t in range(0,201,20):
        x=left+t*scale
        parts.append(f'<line x1="{x}" x2="{x}" y1="38" y2="{height-25}" stroke="#ccd5e0" stroke-width=".6"/><text x="{x}" y="{height-8}" font-size="11" font-family="sans-serif">{t}</text>')
    parts.append('</svg>')
    return ''.join(parts)


def main():
    from reportlab.lib import colors
    from reportlab.lib.enums import TA_CENTER
    from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
    from reportlab.lib.pagesizes import A4
    from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, PageBreak, KeepTogether
    from reportlab.graphics.shapes import Drawing, Rect, String, Line
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    font_dir=Path('C:/Windows/Fonts')
    if (font_dir/'arial.ttf').exists():
        pdfmetrics.registerFont(TTFont('ReportFont',str(font_dir/'arial.ttf')))
        pdfmetrics.registerFont(TTFont('ReportFont-Bold',str(font_dir/'arialbd.ttf')))
        pdfmetrics.registerFontFamily('ReportFont',normal='ReportFont',bold='ReportFont-Bold',italic='ReportFont',boldItalic='ReportFont-Bold')
    m=read('ml_metrics.json'); schedules=read('schedules.json'); network=read('network_load.json')
    demo=read('demo.json'); intelligent=read('intelligent.json'); sync=read('synchronization.json')
    decisions=demo['results'][0]['decisions']
    native=(ART/'posix_results.txt').read_text(encoding='utf-8') if (ART/'posix_results.txt').exists() else 'Validation native non exécutée dans cet environnement.'
    sections=[]
    def heading(title): sections.append(('h',title))
    def para(text): sections.append(('p',text))
    def table(headers,rows): sections.append(('table',[headers]+rows))
    def figure(result,name,title):
        (OUT/name).write_text(gantt_svg(result,title),encoding='utf-8')
        sections.append(('figure',(result,name,title)))
    def page(): sections.append(('page',None))

    heading('1. Cadrage et scénario retenu')
    para('Le projet traite la gestion des correspondances menacées dans un aéroport simulé. Un retard, une fermeture de porte et une file de sécurité conduisent à réévaluer le risque, à ordonner les demandes et à réserver des ressources sans conflit. Les données, le modèle appris et les résultats sont livrés avec le code.')
    para('Scénario : TU701 arrive normalement à 10 h 20, avec une correspondance à 11 h 15 (55 minutes initialement disponibles). Un retard de 25 minutes laisse 30 minutes après arrivée. La porte G12 est indisponible ; 150 personnes attendent au contrôle ; 35 passagers doivent rejoindre une autre porte distante de 450 mètres. TU702 et TU703 constituent des cas concurrents moins risqués. Le retard est une variable séparée du délai initial de 55 minutes : il ne faut pas le soustraire deux fois.')
    table(['Entité','Données / rôle'],[
        ['Vol','Identifiant, retard, délai initial de correspondance, porte, distance'],
        ['Passagers','Taille du groupe en correspondance, file de sécurité'],
        ['Ressources','Portes G15/G18/G20 ; deux bus partagés ; G12 indisponible'],
        ['Entrées','Événements retard / fermeture / file, consolidés en snapshot'],
        ['Sorties','Risque, ordre des décisions, porte exclusive et assistance fast_track ou standard']])
    para('Les horodatages 10 h 05 et 10 h 10 sont des heures du scénario. Ils ne représentent pas cinq minutes d’attente réelle : le rejeu est accéléré. Chaque lot est évalué puis ses réservations sont libérées ; il ne modélise pas un stationnement prolongé des avions. La démonstration s’exécute avec 25 minutes de retard et une file de 150 personnes, modifiables depuis l’interface.')
    heading('2. Architecture et chaîne intégrée')
    para('Processus A : Flight/Passenger (processus principal), deux observateurs périodiques, génération des événements et réception des décisions. Processus B : Decision, serveur TCP et gestionnaire unique des ressources. Processus C : AI-Edge, serveur TCP exécutant le modèle. Les trois processus sont distincts et utilisent la boucle locale 127.0.0.1, avec des ports attribués par le système.')
    sections.append(('architecture',None))
    para('Flux : A → snapshot et événements → B → trois demandes de prédiction concurrentes → C → probabilités → B → plan RM/DM/EDF et travaux souples → réservation des portes → transport protégé par sémaphore → réponse à A. L’ordre logique calculé par le simulateur est utilisé pour l’admission aux portes. Les réponses TCP reviennent réellement au producteur.')
    table(['Niveau','Choix et justification'],[
        ['Edge','Inférence locale : petit modèle et latence faible ; aucune dépendance à Internet'],
        ['Apprentissage hors ligne','Génération et entraînement avant exécution ; équivalent pédagogique d’un traitement Cloud'],
        ['État partagé','Un seul propriétaire des portes ; requêtes de lots sérialisées, inférences concurrentes'],
        ['Transport','JSON délimité par saut de ligne, limite 64 KiB, timeout 5 secondes, identifiant de corrélation']])
    para('Chaque message contient id, type, origin, timestamp UTC et payload ; une réponse ajoute correlation_id. Les temps locaux sont mesurés par horloge monotone. Les temps UTC permettent la traçabilité, mais ne servent pas à calculer une latence entre horloges non synchronisées. L’architecture tourne sur une seule machine : elle démontre une distribution entre processus, pas la résilience d’un réseau aéroportuaire réel.')
    page()
    heading('3. Données et apprentissage automatique')
    para('Le jeu contient 5 000 observations synthétiques, générées avec la graine 2026 puis mélangées avec la graine 7. La séparation est de 4 000 lignes d’apprentissage et 1 000 lignes de test. Les moyennes et écarts types sont calculés uniquement sur l’apprentissage. Les identifiants de vols ne sont pas des variables du modèle.')
    table(['Variable','Domaine de génération'],[
        ['Retard (minutes)','Uniforme de 0 à 45'],['Délai initial de correspondance (minutes)','Uniforme de 35 à 100'],
        ['Distance entre portes (mètres)','Uniforme de 100 à 1 200'],['Personnes au contrôle','Entier de 0 à 180'],
        ['Passagers en correspondance','Entier de 5 à 80'],['Porte indisponible','0 ou 1']])
    para('La vérité synthétique est construite à partir d’un besoin de temps : retard + distance/75 + file/8 + groupe×0,08 + fermeture×8 + 12 + bruit gaussien d’écart type 7 minutes. L’étiquette vaut 1 si ce besoin dépasse le délai initial de correspondance. Le bruit est une information cachée, absente des entrées. Le label n’est jamais fourni à predict().')
    para('Une régression logistique apprend p = sigmoid(b + somme(wj × zj)), où zj est la variable standardisée. L’entraînement réalise 240 mises à jour de gradient par lot complet, pas de 0,25 et régularisation L2 de 0,001. Le fichier model.json contient les poids appris, le biais, la normalisation et les noms des variables. L’inférence s’effectue sans réentraîner le modèle.')
    table(['Mesure sur test indépendant','Résultat'],[
        ['Exactitude',f"{m['accuracy']:.3%}"],['Précision',f"{m['precision']:.3%}"],['Rappel',f"{m['recall']:.3%}"],
        ['F1',f"{m['f1']:.4f}"],['Score de Brier',f"{m['brier']:.4f}"],
        ['TP / FP / FN / TN',' / '.join(str(m['confusion'][k]) for k in ['tp','fp','fn','tn'])],
        ['Inférence moyenne / p95 (1 000 appels)',f"{m['inference_mean_ms']:.6f} / {m['inference_p95_ms']:.6f} ms"]])
    para('Ces performances mesurent la capacité à retrouver les règles du générateur ; elles ne valident pas une prédiction sur des vols réels. Le modèle a la même famille de distribution à l’entraînement et au test. La probabilité n’est pas calibrée sur un aéroport réel, et le seuil d’assistance 0,65 est un choix pédagogique. L’évaluation d’un vrai déploiement exigerait des données externes et des tests de dérive.')
    page()
    heading('4. Modélisation temporelle et concurrence')
    para('Deux niveaux sont volontairement distingués. Le programme possède de vrais threads et processus mesurés en temps physique. L’étude RM/DM/EDF utilise des jobs abstraits sur un processeur unique avec une résolution de 1 ms. Les budgets CPU ne sont pas des WCET prouvés des fonctions Python.')
    table(['Tâche réelle','Type','Période / interarrivée','Deadline / criticité'],[
        ['FlightMonitor','Périodique','100 ms','100 ms, surveillance'],
        ['PassengerMonitor','Périodique','500 ms','500 ms, surveillance'],
        ['Inférence','Apériodique événementielle','Selon snapshot','Objectif 200 ms, souple'],
        ['Décision / allocation','Apériodique événementielle','Selon snapshot','Objectif 100 ms, souple'],
        ['Alerte conceptuelle','Sporadique si arrivée minimale imposée','Non revendiquée dans le générateur','À isoler sur noyau TR pour garantie dure'],
        ['Entraînement / rapport','Hors ligne','Sans période','Non critique']])
    para('Les observateurs utilisent des dates de réveil absolues et perf_counter(), enregistrent exécution, jitter et réponse depuis la libération prévue, puis s’arrêtent par Event et join. Ils observent un compteur de snapshots ; ils ne sont pas des capteurs physiques. Les jobs d’inférence sont de vrais appels concurrents via un pool de trois threads. Le sémaphore d’admission impose un seul lot décisionnel actif ; quatre producteurs simultanés créent une attente observable dans l’expérience de charge.')
    observations=demo['periodic_observations']
    rows=[]
    for task in ['FlightMonitor','PassengerMonitor']:
        samples=[r for r in observations if r['task']==task]
        rows.append([task,str(len(samples)),f"{max(r['execution_ms'] for r in samples):.4f}",f"{max(r['jitter_ms'] for r in samples):.4f}",str(sum(r['deadline_missed'] for r in samples))])
    table(['Observateur','Activations','Exécution max ms','Jitter max ms','Retards observés'],rows)
    para('Un maximum mesuré sur cette courte exécution n’est pas une borne garantie. Le jitter de l’OS peut dominer l’inférence. Le GIL limite le parallélisme CPU des threads Python ; les trois processus permettent une séparation réelle, tandis que les threads servent aux entrées/sorties et à la synchronisation.')
    heading('5. Moniteur de portes et sémaphore de bus')
    para('Le moniteur Resources associe Condition, verrou et état propriétaire par porte. reserve() réalise recherche et écriture dans la même section critique. L’attente utilise une boucle while et une limite monotone ; release() libère seulement les portes du vol et signale les attentes. Deux appels pour le même vol retrouvent sa réservation. Un BoundedSemaphore(2) borne les transports simultanés et est libéré dans finally.')
    table(['Expérience','Observation'],[
        ['Sans transaction atomique',str(sync['unsafe_claims'])+' : deux succès sur une même porte'],
        ['Avec moniteur',str(sync['safe_claims'])+' : deux portes distinctes'],
        ['Sémaphore compteur',f"Pic observé : {sync['peak_buses']} bus ; capacité {sync['bus_capacity']}"]])
    para('La barrière force les deux lectures avant les écritures pour rendre le défaut reproductible. Le problème est une opération « vérifier puis réserver » non atomique ; il reste possible malgré le GIL. Le test de stress effectue 60 réservations/libérations avec 12 threads. Les bus attendent hors du verrou du moniteur, ce qui évite de bloquer toute réservation pendant le transport. Aucune équité FIFO des sémaphores n’est revendiquée.')
    page()
    heading('6. Étude RM, DM et EDF')
    table(['Jeu','Safety (C,T,D)','Flow (C,T,D)','AI (C,T,D)','Utilisation'],[
        ['Normal','(2,20,20)','(4,50,15)','(8,100,80)','0,26'],
        ['Échéance serrée','(4,20,20)','(8,50,10)','(10,100,80)','0,46'],
        ['Surcharge','(10,20,20)','(15,50,15)','(40,100,80)','1,20']])
    para('Hypothèses : tâches indépendantes, libérations synchrones à t=0, D≤T, coûts entiers fixes, préemption gratuite, aucun blocage ni communication dans C, processeur unique et conservation des jobs tardifs. Chaque simulation couvre 200 ms, soit deux hyperpériodes de 100 ms. Les jobs de deadline au plus 200 ms sont évalués ; une fin exactement à la deadline est valide. Un job encore incomplet à son échéance compte comme dépassement.')
    para('RM attribue la priorité à la période la plus courte : Safety, Flow, AI. DM utilise la deadline relative : Flow, Safety, AI. EDF utilise la plus proche deadline absolue du job prêt. Les ex æquo sont départagés de manière déterministe. Aucun abandon automatique des jobs tardifs n’est effectué.')
    table(['Jeu','RM : dépassements','DM : dépassements','EDF : dépassements'],[
        [label]+[str(schedules[key][p]['deadline_misses']) for p in ['RM','DM','EDF']]
        for label,key in [('Normal','normal'),('Échéance serrée','tight'),('Surcharge','overload')]])
    para('Pour RM et DM, le calcul exact de réponse à priorité fixe itère R = C + somme(ceil(R/Th) × Ch) pour les tâches de priorité supérieure, avec blocage B=0. Le point fixe doit rester inférieur ou égal à D. Pour le jeu normal : RM donne Safety=2, Flow=6 et AI=14 ms ; DM donne Flow=4, Safety=6 et AI=14 ms. Pour le jeu serré, Flow atteint 12 ms sous RM, au-delà de sa deadline de 10 ms, contre 8 ms sous DM.')
    para('Analyse manuelle du jeu serré : RM exécute Safety [0,4[, puis Flow [4,12[ : la deadline 10 ms est manquée. DM et EDF exécutent Flow [0,8[, Safety [8,12[, puis AI [12,20[ ; Safety préempte ensuite AI à 20 ms et AI termine à 26 ms. Le code produit les intervalles complets pour vérifier ces calculs.')
    para('Pour EDF à deadlines contraintes, U≤1 ne suffit pas : le test vérifie dbf(t)=somme(max(0,floor((t-Di)/Ti)+1)×Ci)≤t aux échéances sur une hyperpériode H. Comme dbf(t+H)=dbf(t)+U×H, U≤1 permet la répétition du test. Le jeu serré est faisable sous EDF ; la surcharge U=1,20 exige plus de capacité qu’un processeur ne peut fournir. Chaque tâche surchargée reste individuellement C≤D : le défaut provient de leur combinaison.')
    figure(schedules['tight']['RM'],'gantt_tight_rm.svg','Échéance serrée — RM — 0 à 200 ms')
    figure(schedules['tight']['DM'],'gantt_tight_dm.svg','Échéance serrée — DM — 0 à 200 ms')
    figure(schedules['tight']['EDF'],'gantt_tight_edf.svg','Échéance serrée — EDF — 0 à 200 ms')
    para('Le nombre de dépassements en surcharge dépend des priorités, du maintien des jobs tardifs et de la fenêtre. Il ne constitue pas un classement général des politiques. La borne de Liu et Layland est suffisante pour RM avec D=T, mais elle ne remplace pas l’analyse de réponse dans nos exemples à deadlines contraintes.')
    page()
    heading('7. Ordonnancement intelligent et effet mesuré')
    para('Le risque issu du modèle agit sur deux décisions : l’ordre des travaux souples de recherche/notification et l’assistance fast_track au seuil 0,65. Les priorités des tâches critiques sont inchangées. Le serveur de travaux souples est un serveur d’arrière-plan : il utilise exclusivement les créneaux sans job critique prêt et peut être préempté chaque milliseconde logique.')
    fixed={j['id']:j['finish'] for j in intelligent['fixed']['soft_jobs']}
    smart={j['id']:j['finish'] for j in intelligent['intelligent']['soft_jobs']}
    table(['Vol','Risque appris','FIFO : réponse logique','IA : réponse logique'],[
        [p['flight'],f"{p['risk']:.2%}",f"{fixed[p['flight']]} ms",f"{smart[p['flight']]} ms"] for p in decisions])
    para('Les trois jobs arrivent à t=0, coûtent chacun 8 ms et utilisent les mêmes tâches critiques. TU701 passe de 40 à 24 ms, soit 16 ms gagnées et 40 % de réduction. Le vol à faible risque attend davantage ; il n’y a pas de gain global de capacité. Le test vérifie l’identité de tous les jobs critiques entre FIFO et IA. Cette garantie est valable dans le modèle indépendant B=0 ; elle ne prouve pas une isolation temporelle du code Python en production.')
    figure(intelligent['fixed'],'gantt_fifo.svg','Travaux souples — FIFO dans les créneaux disponibles')
    figure(intelligent['intelligent'],'gantt_intelligent.svg','Travaux souples — priorité par risque IA')
    para('Dans l’intégration, Decision utilise les dates de fin du plan simulé pour ordonner les réservations réelles. Le temps logique de 24 ms est un résultat de simulation ; il n’est pas une attente imposée au thread de réservation. Les décisions sont appliquées immédiatement après le calcul du plan. Le temps physique est enregistré séparément.')
    heading('8. Mesures distribuées et charge')
    table(['Décision','Porte','Action','Inférence ms','RTT AI ms','Décision locale ms'],[
        [p['flight'],p['gate'],p['action'],f"{p['inference_ms']:.4f}",f"{p['ai_rtt_ms']:.3f}",f"{p['decision_ms']:.3f}"] for p in decisions])
    para(f"La réponse complète au producteur prend {demo['rtt_ms'][0]:.3f} ms dans la trace livrée. Le temps de décision local part de l’entrée du traitement, après admission du lot ; le RTT inclut la communication, l’attente d’admission et le transport simulé. Le démarrage des processus est exclu du chronométrage réseau. Le RTT de l’inférence inclut le service et la sérialisation : ce n’est pas une latence réseau pure.")
    rows=[]
    for key,v in network.items():
        lat=v['rtt_ms']; p95=sorted(lat)[max(0,__import__('math').ceil(.95*len(lat))-1)]
        rows.append([key,str(v['concurrency']),str(v['tcp_request_reply_pairs']),f"{statistics.mean(lat):.2f}",f"{p95:.2f}",f"{v['snapshots_per_second']:.1f}"])
    table(['Snapshots','Producteurs','Paires TCP','RTT moyen ms','RTT p95 ms','Lots/s'],rows)
    para('Une requête de snapshot déclenche trois requêtes AI : quatre échanges requête/réponse par lot. Le cas 1 est séquentiel ; les cas 10/20/40 utilisent quatre producteurs simultanés et une admission décisionnelle unique. Passer de 20 à 40 double le volume à concurrence constante. La hausse du temps de réponse révèle la contention ; les résultats reflètent une seule campagne locale, avec effets de démarrage des threads et jitter. Les échantillons RTT bruts permettent de répéter l’étude.')
    para('Les limites de trame, les timeouts et le plafond de producteurs rendent le rejeu contrôlé. Le serveur pédagogique ne limite pas le nombre de connexions d’un client externe malveillant. Aucun mécanisme de retry ou de déduplication réseau n’est implémenté : le test local garantit un seul envoi par lot, pas une sémantique exactement une fois en cas de panne.')
    page()
    heading('9. Validation POSIX native')
    para('Le complément C s’exécute sous Linux. Il utilise pthread_create/join, pthread_mutex, pthread_cond, sem_init/wait/post et clock_nanosleep avec TIMER_ABSTIME et CLOCK_MONOTONIC. Quatre observateurs périodiques montrent les activations concurrentes. Ils ne sont pas le modèle ML : le modèle et les échanges distribués appartiennent à l’application Python intégrée.')
    para('Le défaut natif est une course logique : lecture et commit sont chacun verrouillés mais la transaction complète ne l’est pas. Une condition force les deux observations avant le commit. Cela montre une double réservation sans introduire de data race C au comportement indéfini. La correction conserve le mutex pendant la recherche et la réservation.')
    for line in native.strip().splitlines(): para(line)
    heading('10. Validation et couverture des milestones')
    table(['Milestone du sujet','Preuve livrée'],[
        ['1 — Scénario et architecture','Sections 1–2, scenario(), interface interactive'],
        ['2 — Données et ML','dataset.csv, model.json, ml_metrics.json ; apprentissage reproductible'],
        ['3 — Tâches et threads','Observateurs Python mesurés, tâches simulées, complément pthread natif'],
        ['4 — Synchronisation','Expérience fautive puis moniteur ; sémaphore de deux bus ; stress 60 réservations'],
        ['5 — RM / DM / EDF','Analyse manuelle, RTA, dbf, cinq chronogrammes, trois niveaux de contraintes'],
        ['6 — IA et priorités','40 → 24 ms pour TU701 ; tâches critiques identiques'],
        ['7 — Distribution','Trois processus, TCP JSON horodaté, retour de décision, campagne de charge'],
        ['8 — Intégration et surcharge','GUI et CLI ; scénario de bout en bout ; traces et tests automatisés'],
        ['Final — Rapport et démonstration','PDF, HTML, présentation, code commenté, données et résultats bruts']])
    para('La suite de validation contient 11 tests : chronologie manuelle et préemption ; jobs tardifs et incomplets ; différence RM/DM ; isolation des jobs critiques ; insuffisance de U≤1 à deadlines contraintes ; conflit reproductible ; timeout/libération/idempotence ; stress d’allocation ; direction du risque et reproductibilité ; trames invalides ; huit snapshots réellement distribués avec quatre producteurs. La sortie exacte est dans artifacts/test_results.txt.')
    heading('11. Démonstration finale et questions orales')
    table(['Étape','Action / résultat à montrer'],[
        ['1','Lancer python -m airport gui ; expliquer les trois processus et les six variables ML'],
        ['2','Entrer retard 25, file 150 ; déclencher ; montrer TU701, sa probabilité et G15'],
        ['3','Désactiver la priorité IA ; relancer ; montrer l’ordre FIFO et distinguer le temps logique du temps physique'],
        ['4','Ouvrir les chronogrammes du jeu serré : RM manque D=10, DM/EDF réussissent'],
        ['5','Montrer synchronization.json puis la sortie POSIX ; expliquer transaction et sémaphore compteur'],
        ['6','Montrer les charges 20/40, les objectifs de réponse et les limites sans noyau temps réel']])
    para('Pourquoi une tâche passe avant une autre ? Pour les jobs critiques : T, D ou deadline absolue selon RM/DM/EDF. Pour les travaux souples : FIFO ou risque appris. Quelle ressource est protégée ? L’état des portes par le moniteur ; deux capacités de transport par le sémaphore. Que se passe-t-il si la charge double ? La file augmente, les objectifs peuvent être dépassés et U>1 rend le jeu critique infaisable sur un processeur. Pourquoi l’IA ne garantit-elle pas la deadline ? Sa sortie est probabiliste ; seule une analyse temporelle fondée sur des hypothèses vérifiées peut établir une garantie.')
    page()
    heading('12. Limites, améliorations et reproductibilité')
    para('Ce livrable est un démonstrateur pédagogique de temps réel souple. Il ne pilote aucun avion. Les coûts du simulateur sont choisis et non déduits d’un WCET certifié. Les observateurs sont légers ; les ressources et durées de transport sont simplifiées. L’occupation des portes est limitée à un lot. Aucun trafic aérien réel, aucun calcul d’itinéraire ni contrôle de piste physique n’est réalisé.')
    para('L’amélioration vers un système déployable exigerait : données externes et calibration, état persistant et déduplication, admission à budget borné, protocole d’héritage de priorité si sections critiques partagées, mesure de WCET sur cible, noyau temps réel et budgets réseau. Les preuves RTA/EDF seraient à recalculer avec blocage, gigue, interruptions et coûts de préemption. L’IA ne doit pas augmenter une priorité critique sans refaire l’admission.')
    para('Reproduction : python -m airport train ; python -m airport experiments ; python -m unittest discover -s tests -v ; python scripts/build_deliverables.py. L’application n’a aucune dépendance Python externe ; ReportLab est nécessaire uniquement pour reconstruire le PDF. Les données et le modèle déjà entraîné sont inclus. Les temps mesurés varient avec la machine et la charge.')
    para(f"Environnement de génération : Python {platform.python_version()}, {platform.system()} {platform.release()}. Date du dossier : 29 novembre 2026, fuseau de référence Africa/Lagos. Les mesures TCP excluent le lancement des processus. Consulter les JSON et les traces, plutôt que considérer un maximum échantillonné comme un WCET.")
    heading('13. Références aux documents fournis')
    table(['Document','Utilisation dans le livrable'],[
        ['Projet-STR-1.pdf, pages 1–7','Exigences, milestones et liste des livrables'],
        ['Chapitre 1-STR, introduction','Contraintes temporelles et distinction dur/souple'],
        ['Chapitre 2-STR, fondements','Tâches, concurrence et états'],
        ['Chapitre 3-STR, synchronisation','Sections critiques, sémaphores, moniteurs et communication'],
        ['Chapitre 4-POSIX','Création de threads et primitives natives'],
        ['Chapitre 5, Python, pages 3–9','Sémaphore compteur, acquisition/libération et concurrence Python'],
        ['Chapitre 6, pages 21–37','Ordonnancement préemptif, RM et DM'],
        ['Chapitre 7, partie 2','EDF et traitement des tâches apériodiques'],
        ['TP1 : pont ; TP2 : métro','Transposition des invariants de capacité et d’exclusion aux portes/bus'],
        ['TP4-Cheddar','Méthode : paramètres des tâches, temps de réponse et chronogrammes']])
    para('Les chapitres et TPs servent de références pédagogiques. Le code ne prétend pas avoir exécuté Cheddar : les chronogrammes viennent du simulateur livré. Les paramètres peuvent être ressaisis dans Cheddar pour une vérification indépendante. Le sujet autorise des données artificielles ; les valeurs produites par le modèle ne reprennent pas des probabilités d’exemple du sujet.')

    # Render HTML and PDF from the same measured content.
    css='''body{font:16px/1.65 system-ui,sans-serif;background:#edf2f8;color:#20324b;margin:0}main{max-width:1060px;margin:auto;background:white;padding:48px}h1{font-size:44px;line-height:1.15}h2{color:#183b65;margin-top:42px}p{max-width:100ch}table{border-collapse:collapse;width:100%;font-size:14px;margin:24px 0}td,th{padding:10px;text-align:left;border-bottom:1px solid #dce4ef}th{background:#183b65;color:white}tr:nth-child(even){background:#f1f5fa}svg{width:100%;height:auto}small{color:#50647e}.cover{padding:45px 0 65px;border-bottom:5px solid #26a596}@media print{body{background:white}main{padding:15px}h2{break-after:avoid}table,svg{break-inside:avoid}}'''
    author_lines='<br/>'.join(html.escape(name) for name in AUTHORS)
    parts=['<!doctype html><html lang="fr"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Rapport — AI Smart Airport</title><style>'+css+'</style><main><div class="cover"><small>INSAT · SYSTÈMES TEMPS RÉEL · 2026–2027</small><h1>AI Smart Airport</h1><p>Gestion intelligente des correspondances</p><p>Rapport technique — 29 novembre 2026<br>Remise prévue : 1er décembre 2026</p><p><strong>Réalisé par</strong><br/>'+author_lines+'</p></div>']
    styles=getSampleStyleSheet()
    styles.add(ParagraphStyle(name='Cover',fontName='Helvetica-Bold',fontSize=32,leading=38,textColor=colors.HexColor('#183b65'),spaceAfter=20))
    styles['BodyText'].fontSize=9.5; styles['BodyText'].leading=14; styles['BodyText'].spaceAfter=9
    styles['Heading2'].textColor=colors.HexColor('#183b65'); styles['Heading2'].spaceBefore=18
    styles.add(ParagraphStyle(name='CellSmall',fontSize=8,leading=11))
    if 'ReportFont' in pdfmetrics.getRegisteredFontNames():
        for name in ['BodyText','CellSmall']:
            styles[name].fontName='ReportFont'
        for name in ['Heading2','Cover']:
            styles[name].fontName='ReportFont-Bold'
    story=[Spacer(1,85),Paragraph('AI SMART<br/>AIRPORT',styles['Cover']),
           Paragraph('Gestion intelligente des correspondances',styles['Heading2']),Spacer(1,25),
           Paragraph('INSAT — Projet Systèmes Temps Réel<br/>Année universitaire 2026–2027<br/>29 novembre 2026 — remise le 1er décembre 2026',styles['BodyText']),
           Spacer(1,35),Paragraph('Réalisé par<br/>'+author_lines,styles['BodyText']),Spacer(1,35),
           Paragraph('Code source, données synthétiques, modèle entraîné, mesures expérimentales, POSIX natif et démonstration interactive.',styles['BodyText']),PageBreak()]
    def escaped(s): return html.escape(str(s))
    for kind,value in sections:
        if kind=='h':
            parts.append('<h2>'+escaped(value)+'</h2>'); story.append(Paragraph(escaped(value),styles['Heading2']))
        elif kind=='p':
            parts.append('<p>'+escaped(value)+'</p>'); story.append(Paragraph(escaped(value),styles['BodyText']))
        elif kind=='page': story.append(Spacer(1,8))
        elif kind=='architecture':
            labels=[('A · Flight / Passenger','Observateurs 100 / 500 ms'),('B · Decision','Plan + moniteur + bus'),('C · AI-Edge','Modèle ML entraîné')]
            svg=['<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1050 165" role="img" aria-label="Architecture distribuée à trois processus">']
            drawing=Drawing(505,92)
            for i,(title,body) in enumerate(labels):
                x=10+i*350
                svg.append(f'<rect x="{x}" y="15" width="320" height="105" rx="12" fill="#183b65"/><text x="{x+18}" y="51" fill="white" font-size="19" font-family="sans-serif">{html.escape(title)}</text><text x="{x+18}" y="82" fill="#b9e9df" font-size="15" font-family="sans-serif">{html.escape(body)}</text>')
                dx=i*172
                drawing.add(Rect(dx,22,160,60,rx=5,ry=5,fillColor=colors.HexColor('#183b65'),strokeColor=None))
                drawing.add(String(dx+8,60,title,fontSize=9,fillColor=colors.white))
                drawing.add(String(dx+8,42,body,fontSize=7,fillColor=colors.HexColor('#b9e9df')))
                if i<2:
                    drawing.add(Line(dx+160,52,dx+172,52,strokeColor=colors.HexColor('#26a596'),strokeWidth=2))
            svg.append('<text x="350" y="150" fill="#183b65" font-size="16" font-family="sans-serif">Événements / décisions ⇄ TCP JSON ⇄ prédictions</text></svg>')
            architecture=''.join(svg)
            (OUT/'architecture.svg').write_text(architecture,encoding='utf-8')
            parts.append(architecture); story.extend([drawing,Spacer(1,8)])
        elif kind=='table':
            parts.append('<table>'+''.join('<tr>'+''.join(f'<{"th" if i==0 else "td"}>{escaped(c)}</{"th" if i==0 else "td"}>' for c in row)+'</tr>' for i,row in enumerate(value))+'</table>')
            cells=[[Paragraph(escaped(c),styles['CellSmall']) for c in row] for row in value]
            t=Table(cells,repeatRows=1,hAlign='LEFT',colWidths=[(A4[0]-90)/len(value[0])]*len(value[0]))
            t.setStyle(TableStyle([('BACKGROUND',(0,0),(-1,0),colors.HexColor('#dbe7f4')),('VALIGN',(0,0),(-1,-1),'TOP'),('BOTTOMPADDING',(0,0),(-1,-1),7),('TOPPADDING',(0,0),(-1,-1),7),('LINEBELOW',(0,0),(-1,-1),.3,colors.HexColor('#ccd5e0')),('ROWBACKGROUNDS',(0,1),(-1,-1),[colors.white,colors.HexColor('#f3f6fa')])]))
            story.extend([t,Spacer(1,12)])
        elif kind=='figure':
            result,name,title=value
            parts.append((OUT/name).read_text(encoding='utf-8'))
            labels=list(dict.fromkeys(s['task'] for s in result['timeline']))
            d=Drawing(505,48+len(labels)*20)
            d.add(String(0,d.height-12,title,fontSize=8,fillColor=colors.HexColor('#183b65')))
            palette={'Safety':'#dc5065','Flow':'#26a596','AI':'#607be8','idle':'#e6eaf0'}
            for i,label in enumerate(labels):
                y=d.height-38-i*20
                d.add(String(0,y+3,label,fontSize=6))
                for seg in result['timeline']:
                    if seg['task']==label:
                        d.add(Rect(62+seg['start']*2.13,y,(seg['end']-seg['start'])*2.13,13,fillColor=colors.HexColor(palette.get(label,'#bf8c37')),strokeColor=None))
            for tick in range(0,201,20):
                d.add(String(62+tick*2.13,2,str(tick),fontSize=6))
            story.extend([d,Spacer(1,12)])
    parts.append('</main></html>')
    (OUT/'Rapport_AI_Smart_Airport.html').write_text(''.join(parts),encoding='utf-8')
    def footer(canvas,doc):
        canvas.saveState(); canvas.setFont('Helvetica',8); canvas.setFillColor(colors.HexColor('#50647e'))
        canvas.drawString(45,25,'AI Smart Airport | Projet STR | Données synthétiques')
        canvas.drawRightString(A4[0]-45,25,str(doc.page)); canvas.restoreState()
    SimpleDocTemplate(str(OUT/REPORT_PDF),pagesize=A4,rightMargin=45,leftMargin=45,topMargin=40,bottomMargin=45,title='AI Smart Airport — Rapport technique',author=', '.join(AUTHORS)).build(story,onFirstPage=footer,onLaterPages=footer)
    build_slides(m,schedules,decisions,fixed,smart,network)
    package()
    print('Generated:',OUT)


def build_slides(m,schedules,decisions,fixed,smart,network):
    author_rows='<br>'.join(' · '.join(html.escape(name) for name in AUTHORS[i:i+2]) for i in range(0,len(AUTHORS),2))
    slides=[('AI Smart Airport','Gestion intelligente des correspondances','Projet STR · INSAT · 1er décembre 2026<br><span style="display:block;margin-top:16px;font-size:clamp(14px,1.6vw,22px);line-height:1.7">'+author_rows+'</span>'),
        ('Le problème','Un retard déclenche plusieurs décisions','TU701 : +25 min · G12 fermée · file de 150 personnes<br>35 correspondances · priorité et ressources partagées'),
        ('Trois processus réels','Flight/Passenger → Decision ⇄ AI-Edge','TCP JSON horodaté · corrélation requête/réponse<br>Threads périodiques · inférences concurrentes · moniteur de portes'),
        ('Un modèle appris',f"{m['accuracy']:.1%} d’exactitude sur test synthétique",'5 000 situations · 80 % apprentissage / 20 % test<br>Régression logistique · 6 variables · aucune donnée réelle'),
        ('Protéger les ressources','Même porte : deux succès → un propriétaire','Barrière : défaut reproductible<br>Moniteur : réservation atomique · sémaphore : deux bus maximum'),
        ('RM / DM / EDF','Une faible utilisation ne suffit pas',f"Jeu serré U=0,46 : RM {schedules['tight']['RM']['deadline_misses']} dépassements ; DM et EDF 0<br>Flow : D=10 ms ; réponse RM=12 ms ; réponse DM=8 ms"),
        ('L’IA change la décision','TU701 : 40 ms → 24 ms','Même charge et mêmes coûts · gain logique de 40 %<br>Les tâches critiques gardent exactement leur exécution'),
        ('Charge et distribution','Doubler le volume met la file sous pression','Trois processus · quatre producteurs · admission par lot<br>Mesurer le RTT et distinguer inférence, file et réseau'),
        ('Démonstration','Modifier le retard et la file en direct','python -m airport gui<br>Activer / désactiver la priorité IA · comparer les chronogrammes'),
        ('Ce que prouvent les résultats','Un démonstrateur intégré et reproductible','11 tests automatisés · expérience POSIX native<br>Temps réel simulé et mesures locales ; garanties conditionnelles au modèle')]
    content=[]
    for i,(k,title,body) in enumerate(slides):
        content.append(f'<section class="slide {"active" if i==0 else ""}"><div class="tag">{html.escape(k)}</div><h1>{html.escape(title)}</h1><p>{body}</p><footer>AI SMART AIRPORT · STR 2026 <span>{i+1} / {len(slides)}</span></footer></section>')
    template='''<!doctype html><html lang="fr"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>AI Smart Airport — Présentation</title><style>*{box-sizing:border-box}body{margin:0;background:#0a1428;color:#edf4ff;font-family:system-ui,sans-serif}.slide{display:none;min-height:100vh;padding:9vh 9vw;position:relative}.active{display:flex;flex-direction:column;justify-content:center}.tag{color:#5cddc4;letter-spacing:.18em;text-transform:uppercase;font-size:15px}h1{font-size:clamp(36px,5.7vw,80px);line-height:1.08;max-width:1150px;margin:28px 0}p{font-size:clamp(20px,2.3vw,32px);line-height:1.6;color:#b9cbe5}footer{position:absolute;bottom:36px;left:9vw;right:9vw;font-size:12px;letter-spacing:.1em}footer span{float:right}nav{position:fixed;right:25px;top:20px;z-index:2}button{background:#1e3656;color:white;border:0;padding:12px 20px;cursor:pointer;margin:4px}@media print{.slide{display:block;break-after:page;min-height:100vh}nav{display:none}}</style><nav><button onclick="move(-1)" aria-label="Diapositive précédente">←</button><button onclick="move(1)" aria-label="Diapositive suivante">→</button></nav>CONTENT<script>let index=0;const slides=[...document.querySelectorAll('.slide')];function move(n){slides[index].classList.remove('active');index=Math.max(0,Math.min(slides.length-1,index+n));slides[index].classList.add('active')}addEventListener('keydown',e=>{if(e.key==='ArrowRight'||e.key===' '){e.preventDefault();move(1)}if(e.key==='ArrowLeft'){e.preventDefault();move(-1)}})</script></html>'''
    (OUT/'Presentation_AI_Smart_Airport.html').write_text(template.replace('CONTENT',''.join(content)),encoding='utf-8')


def package():
    archive=OUT/'AI_Smart_Airport_Projet.zip'
    with zipfile.ZipFile(archive,'w',zipfile.ZIP_DEFLATED) as z:
        for folder in ['airport','native','tests','scripts','artifacts','livrables']:
            for p in (ROOT/folder).rglob('*'):
                if p.is_file() and '__pycache__' not in p.parts and p.suffix not in ('.zip','.pyc') and p.name != 'Rapport_AI_Smart_Airport.pdf':
                    z.write(p,Path('AI_Smart_Airport')/p.relative_to(ROOT))
        for filename in ['README.md','run_demo.bat','.gitignore']:
            z.write(ROOT/filename,Path('AI_Smart_Airport')/filename)


if __name__=='__main__':
    main()
