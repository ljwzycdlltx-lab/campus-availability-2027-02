"""Verify TLS using the platform trust store and SNI. Only public certificate metadata is retained."""
from datetime import datetime,timezone
import concurrent.futures,hashlib,ipaddress,socket,ssl

def inspect_endpoint(host,address):
 with socket.create_connection((address,443),timeout=12) as conn:
  with ssl.create_default_context().wrap_socket(conn,server_hostname=host) as tls:
   cert=tls.getpeercert()
   def iso(k):return datetime.fromtimestamp(ssl.cert_time_to_seconds(cert[k]),timezone.utc).isoformat()
   return dict(address=address,host=host,tls=tls.version(),verified=True,
               fingerprint=hashlib.sha256(tls.getpeercert(binary_form=True)).hexdigest(),
               serial=cert['serialNumber'],issuer=dict(pair for group in cert['issuer'] for pair in group),
               validFrom=iso('notBefore'),expires=iso('notAfter'))

def inspect(host):
 addrs=sorted({row[4][0] for row in socket.getaddrinfo(host,443,type=socket.SOCK_STREAM)})
 # Compare every IPv4 endpoint in this DNS answer. On IPv6-only DNS use those endpoints.
 targets=[a for a in addrs if ipaddress.ip_address(a).version==4] or addrs
 with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
  edges=list(pool.map(lambda a:inspect_endpoint(host,a),targets))
 return addrs,edges

def rotation(edges,baseline,deadline):
 previous=datetime.fromisoformat(baseline['expires'])
 later=[datetime.fromisoformat(e['expires'])>previous and
        e['fingerprint'] not in baseline['fingerprints'] for e in edges]
 cover=all(datetime.fromisoformat(e['expires'])>=deadline for e in edges)
 if all(later) and cover:return '已实测换证并覆盖保障期'
 if any(later):return '已观测换证，部分节点或有效期仍待确认'
 return '仍出示基线证书，尚未实测换证'
