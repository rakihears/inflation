import urllib.request
import xml.etree.ElementTree as ET
from bs4 import BeautifulSoup
import os
from datetime import datetime

def update_nfo_readme():
    url = "https://portal.amfiindia.com/rssNAV.aspx?nfo=y"
    
    # Fetch XML
    print(f"Fetching NFO data from {url}")
    req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0'})
    try:
        response = urllib.request.urlopen(req)
        xml_data = response.read()
    except Exception as e:
        print(f"Error fetching data: {e}")
        return
        
    # Parse XML
    try:
        root = ET.fromstring(xml_data)
        items = root.findall('.//item')
    except Exception as e:
        print(f"Error parsing XML: {e}")
        return
        
    print(f"Found {len(items)} NFO items. Generating Markdown...")
    
    # Generate Markdown Content
    md_content = "# Latest New Fund Offers (NFOs)\n\n"
    md_content += f"*Last Updated: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}*\n\n"
    md_content += "Data sourced from [AMFI](https://www.amfiindia.com/).\n\n"
    
    for item in items:
        title = item.find('title').text if item.find('title') is not None else "Unknown Title"
        desc_html = item.find('description').text if item.find('description') is not None else ""
        pub_date = item.find('pubDate').text if item.find('pubDate') is not None else "Unknown Date"
        
        md_content += f"## {title}\n\n"
        md_content += f"**Publication Date**: {pub_date}\n\n"
        
        if desc_html:
            soup = BeautifulSoup(desc_html, 'html.parser')
            rows = soup.find_all('tr')
            
            if rows:
                md_content += "| Attribute | Value |\n"
                md_content += "| :--- | :--- |\n"
                for r in rows:
                    cells = r.find_all('td')
                    if len(cells) >= 2:
                        key = cells[0].get_text(strip=True).replace("|", "\\|")
                        val = cells[1].get_text(strip=True).replace("|", "\\|")
                        md_content += f"| **{key}** | {val} |\n"
                md_content += "\n"
    
    # Write to NFOReadMe.md
    readme_path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "NFOReadMe.md")
    
    with open(readme_path, "w", encoding="utf-8") as f:
        f.write(md_content)
        
    print(f"Successfully updated {readme_path}")

if __name__ == "__main__":
    update_nfo_readme()
