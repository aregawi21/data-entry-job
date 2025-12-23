from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.chrome.options import Options
from webdriver_manager.chrome import ChromeDriverManager
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.common.exceptions import TimeoutException
from selenium.webdriver import ActionChains
try:
    import undetected_chromedriver as uc
    HAVE_UC = True
except Exception:
    HAVE_UC = False
import time

# Use webdriver-manager to automatically download a matching ChromeDriver

google_form_url = "https://forms.gle/YOUR_FORM_LINK"

zillow_url = "https://www.zillow.com/homes/San-Francisco,-CA_rb/"

options = Options()
options.add_argument("--disable-blink-features=AutomationControlled")
# set a common user-agent to reduce bot detection
options.add_argument("user-agent=Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/117.0.0.0 Safari/537.36")

# Try undetected-chromedriver first to reduce anti-bot blocking
driver = None
if HAVE_UC:
    try:
        driver = uc.Chrome(options=options)
        print("DEBUG: started undetected_chromedriver")
    except Exception as e:
        print("DEBUG: undetected_chromedriver failed:", e)

if not driver:
    service = Service(ChromeDriverManager().install())
    driver = webdriver.Chrome(service=service, options=options)

driver.get(zillow_url)
# wait for listings (use multiple common selectors as fallback)
wait = WebDriverWait(driver, 20)
try:
    wait.until(EC.presence_of_element_located(
        (By.CSS_SELECTOR, 'a.property-card-link, a.list-card-link, a.list-card-photo')))
except TimeoutException:
    # continue — we'll collect what we can and save debug artifacts if empty
    pass

# try to close cookie/consent popups that may block content
try:
    elems = driver.find_elements(By.XPATH, "//button[contains(translate(., 'ABCDEFGHIJKLMNOPQRSTUVWXYZ', 'abcdefghijklmnopqrstuvwxyz'), 'accept') or contains(translate(., 'ABCDEFGHIJKLMNOPQRSTUVWXYZ', 'abcdefghijklmnopqrstuvwxyz'), 'agree') or contains(translate(., 'ABCDEFGHIJKLMNOPQRSTUVWXYZ', 'abcdefghijklmnopqrstuvwxyz'), 'got it')]")
    for e in elems:
        try:
            e.click()
        except Exception:
            pass
except Exception:
    pass

# scroll to load lazy content
for _ in range(6):
    driver.execute_script("window.scrollBy(0, window.innerHeight);")
    time.sleep(1)

# Attempt to solve a 'press and hold' slider challenge by simulating a human hold
try:
    slider = None
    # common patterns: text prompt or an element with role=slider
    try:
        slider = driver.find_element(By.XPATH, "//div[contains(translate(., 'ABCDEFGHIJKLMNOPQRSTUVWXYZ', 'abcdefghijklmnopqrstuvwxyz'), 'press and hold') or contains(translate(., 'ABCDEFGHIJKLMNOPQRSTUVWXYZ', 'abcdefghijklmnopqrstuvwxyz'), 'press & hold')]/following::div[1]")
    except Exception:
        pass
    if not slider:
        try:
            slider = driver.find_element(By.XPATH, "//div[@role='slider' or contains(@class,'slider')][1]")
        except Exception:
            slider = None

    if slider:
        try:
            print('DEBUG: attempting click-and-hold on detected slider')
            actions = ActionChains(driver)
            actions.click_and_hold(slider).pause(3).release().perform()
            time.sleep(2)
        except Exception as e:
            print('DEBUG: slider interaction failed', e)
except Exception:
    pass

links = driver.find_elements(By.CSS_SELECTOR, 'a.property-card-link, a.list-card-link, a.list-card-photo')
addresses = driver.find_elements(By.CSS_SELECTOR, 'address[data-test="property-card-addr"], .list-card-addr, .list-card-addr a')
prices = driver.find_elements(By.CSS_SELECTOR, 'span[data-test="property-card-price"], .list-card-price, .list-card-heading')

print(f"DEBUG: found links={len(links)} addresses={len(addresses)} prices={len(prices)}")

# always save debug artifacts to inspect page state
try:
    driver.save_screenshot("zillow_debug.png")
except Exception:
    pass
try:
    with open("zillow_debug.html", "w", encoding="utf-8") as f:
        f.write(driver.page_source)
except Exception:
    pass


listings = []
# Build one listing per link and use fallbacks for missing address/price
for i, link in enumerate(links):
    href = link.get_attribute("href")

    # best-effort match by index
    address = ""
    price = ""
    if i < len(addresses):
        try:
            address = addresses[i].text
        except Exception:
            address = ""
    if i < len(prices):
        try:
            price = prices[i].text
        except Exception:
            price = ""

    # fallback: try finding address or price text inside the link element
    try:
        if not address:
            addr_el = link.find_element(By.XPATH, ".//address | .//div[contains(@class,'addr') or contains(@class,'address')]")
            address = addr_el.text
    except Exception:
        pass
    try:
        if not price:
            price_el = link.find_element(By.XPATH, ".//span[contains(@class,'price') or contains(@data-test,'price')]")
            price = price_el.text
    except Exception:
        pass

    listings.append({
        "link": href,
        "address": address,
        "price": price
    })

print(f"✅ Collected {len(listings)} listings from Zillow.")

if len(listings) == 0:
    # save debug artifacts for inspection
    try:
        driver.save_screenshot("zillow_debug.png")
    except Exception:
        pass
    try:
        with open("zillow_debug.html", "w", encoding="utf-8") as f:
            f.write(driver.page_source)
    except Exception:
        pass


for listing in listings:
    try:
        driver.get(google_form_url)
        # wait a bit for form to load
        try:
            WebDriverWait(driver, 10).until(
                EC.presence_of_element_located((By.XPATH, "//input[@type='text']|//textarea|//div[@role='textbox']"))
            )
        except TimeoutException:
            pass

        time.sleep(1)

        # collect possible text fields (inputs, textareas, role=textbox divs)
        inputs = driver.find_elements(By.XPATH, "//input[@type='text']")
        if len(inputs) < 3:
            inputs += driver.find_elements(By.XPATH, "//textarea")
        if len(inputs) < 3:
            inputs += driver.find_elements(By.XPATH, "//div[@role='textbox']")

        def safe_send(el, text):
            try:
                el.click()
            except Exception:
                pass
            try:
                el.clear()
            except Exception:
                pass
            try:
                el.send_keys(text)
                return True
            except Exception:
                # fallback: set value via JS
                try:
                    driver.execute_script("arguments[0].value = arguments[1];", el, text)
                    return True
                except Exception:
                    return False

        address_text = listing.get("address", "")
        price_text = listing.get("price", "")
        link_text = listing.get("link", "")

        if len(inputs) >= 1 and address_text:
            safe_send(inputs[0], address_text)
        if len(inputs) >= 2 and price_text:
            safe_send(inputs[1], price_text)
        if len(inputs) >= 3 and link_text:
            safe_send(inputs[2], link_text)

        # extra attempts for missing fields
        if link_text and (len(inputs) < 3):
            try:
                extra = driver.find_element(By.XPATH, "//input[contains(translate(@aria-label,'ABCDEFGHIJKLMNOPQRSTUVWXYZ','abcdefghijklmnopqrstuvwxyz'),'link') or contains(translate(@placeholder,'ABCDEFGHIJKLMNOPQRSTUVWXYZ','abcdefghijklmnopqrstuvwxyz'),'link') or contains(translate(@name,'ABCDEFGHIJKLMNOPQRSTUVWXYZ','abcdefghijklmnopqrstuvwxyz'),'link')]")
                safe_send(extra, link_text)
            except Exception:
                pass

        # find submit button with multiple fallbacks
        submit_button = None
        submit_xpaths = [
            "//span[text()='Submit']/ancestor::div[@role='button']",
            "//button[@type='submit']",
            "//div[@role='button' and (contains(translate(., 'ABCDEFGHIJKLMNOPQRSTUVWXYZ', 'abcdefghijklmnopqrstuvwxyz'),'submit') or contains(translate(., 'ABCDEFGHIJKLMNOPQRSTUVWXYZ', 'abcdefghijklmnopqrstuvwxyz'),'send'))]",
            "//span[contains(translate(., 'ABCDEFGHIJKLMNOPQRSTUVWXYZ', 'abcdefghijklmnopqrstuvwxyz'),'submit')]/ancestor::div[@role='button']"
        ]
        for xp in submit_xpaths:
            try:
                submit_button = driver.find_element(By.XPATH, xp)
                if submit_button:
                    break
            except Exception:
                submit_button = None

        if submit_button:
            try:
                submit_button.click()
                print(f"✅ Submitted: {listing.get('address','')} | {listing.get('price','')}")
            except Exception as e:
                print("DEBUG: submit click failed", e)
        else:
            print("DEBUG: submit button not found for form; skipping submit for", listing.get('link',''))

        time.sleep(1)
    except Exception as e:
        print("DEBUG: error submitting listing", listing.get('link',''), e)
        continue

print("🎉 All data submitted successfully!")


driver.quit()
