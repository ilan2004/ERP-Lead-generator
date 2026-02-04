import whois
import dns.resolver
import logging
import time
import threading
from termcolor import colored
from queue import Queue

logger = logging.getLogger(__name__)

class WhoisEnricher:
    def __init__(self, output_file="leads.csv"):
        self.output_file = output_file
        # Initialize file with headers if not exists
        try:
            with open(self.output_file, 'x', encoding='utf-8') as f:
                f.write("domain,source,registration_date,registrar,registrant,registrant_email,has_mx,mx_provider,timestamp\n")
        except FileExistsError:
            pass

    def get_mx_records(self, domain):
        """Checks MX records to identify email provider."""
        try:
            records = dns.resolver.resolve(domain, 'MX')
            mx_hosts = [str(r.exchange).lower() for r in records]
            
            provider = "Unknown"
            if any("google" in host for host in mx_hosts) or any("gmail" in host for host in mx_hosts):
                provider = "Google Workspace"
            elif any("outlook" in host for host in mx_hosts) or any("microsoft" in host for host in mx_hosts) or any("protection.outlook.com" in host for host in mx_hosts):
                provider = "Microsoft 365"
            elif any("zoho" in host for host in mx_hosts):
                provider = "Zoho"
            elif any("godaddy" in host for host in mx_hosts) or any("secureserver" in host for host in mx_hosts):
                provider = "GoDaddy"
            else:
                provider = "Other (" + mx_hosts[0][:20] + "...)"

            return True, provider
        except (dns.resolver.NoAnswer, dns.resolver.NXDOMAIN, dns.resolver.LifetimeTimeout):
            return False, "None"
        except Exception:
            return False, "Error"

    def enrich_domain(self, domain_data):
        domain = domain_data['domain']
        source = domain_data.get('source', 'unknown')
        timestamp = domain_data.get('timestamp', time.time())
        
        logger.info(f"Enriching: {domain}")
        
        # 1. WHOIS Lookup
        try:
            # Python-whois is a wrapper. It might fail for some TLDs if local whois is not installed or parsing fails.
            w = whois.whois(domain)
            
            # Extract relevant fields (handling lists vs strings)
            def get_first(val):
                if isinstance(val, list):
                    return str(val[0])
                return str(val) if val else "N/A"

            reg_date = get_first(w.creation_date)
            registrar = get_first(w.registrar)
            registrant = get_first(w.org) # 'org' is often Registrant Organization
            if registrant == "N/A":
                registrant = get_first(w.name)
            email = get_first(w.emails)

        except Exception as e:
            logger.warning(f"WHOIS failed for {domain}: {e}")
            reg_date = "Unknown"
            registrar = "Unknown"
            registrant = "Unknown"
            email = "Unknown"

        # 2. DNS/MX Check
        has_mx, mx_provider = self.get_mx_records(domain)
        
        # 3. Quality Filter (Simple)
        # If no MX records and WHOIS failed, it's likely a parked or invalid domain
        if not has_mx and reg_date == "Unknown":
            logger.info(colored(f"Skipping {domain} (No Data)", "red"))
            return

        logger.info(colored(f"[LEAD] {domain} | {mx_provider} | {registrant}", "green"))

        # 4. Save to CSV
        # Simple append mode. In production, use DB.
        csv_line = f"{domain},{source},{reg_date},{registrar},{registrant},{email},{has_mx},{mx_provider},{timestamp}\n"
        # Sanitize CSV injection protection or simple comma replacement could go here
        csv_line = csv_line.replace("\n", "").replace("\r", "") + "\n" # Ensure clean line
        
        # Re-construct properly for CSV (handling commas in fields)
        # Using a quick manual string build for MVP speed, pandas/csv module is safer but more verbose for single line append
        import csv
        with open(self.output_file, 'a', newline='', encoding='utf-8') as f:
            writer = csv.writer(f)
            writer.writerow([
                domain, source, reg_date, registrar, registrant, email, has_mx, mx_provider, timestamp
            ])

class EnrichmentWorker(threading.Thread):
    def __init__(self, queue: Queue, enricher: WhoisEnricher):
        super().__init__()
        self.queue = queue
        self.enricher = enricher
        self.daemon = True # Kill when main exits

    def run(self):
        while True:
            domain_data = self.queue.get()
            try:
                self.enricher.enrich_domain(domain_data)
            except Exception as e:
                logger.error(f"Worker Error: {e}")
            finally:
                self.queue.task_done()
