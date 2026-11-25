from pymongo import MongoClient
import os
from dotenv import load_dotenv
load_dotenv()
from config import DB_NAME

client = MongoClient(os.getenv('MONGO_URI'))
db = client[DB_NAME]

# ================= TEMPLES - Sab States Wise =================
# state field isliye hai taaki location filter kaam kare
temples = [
  # --- UTTARAKHAND ---
  {"name": "Kedarnath Dham", "location": "Kedarnath, Uttarakhand", "state": "Uttarakhand", "deity": "Lord Shiva", "darshan_timings": "4 AM - 9 PM", "entry_fee": "Free", "best_time": "May - Oct", "description": "Kedarnath is one of 12 Jyotirlingas. Temple May to Nov open. Trek 16 km from Gaurikund. Helicopter from Phata / Sersi. Guided Darshan and Yatra Packages available on Naman Darshan."},
  {"name": "Badrinath", "location": "Badrinath, Uttarakhand", "state": "Uttarakhand", "deity": "Lord Vishnu", "darshan_timings": "4:30 AM - 9 PM", "entry_fee": "Free", "best_time": "May - Oct", "description": "Badrinath is one of Char Dham. May to Nov open. Mana Village - last Indian village nearby."},
  {"name": "Gangotri", "location": "Uttarkashi, Uttarakhand", "state": "Uttarakhand", "deity": "Goddess Ganga", "darshan_timings": "6 AM - 8 PM", "entry_fee": "Free", "best_time": "May - Oct", "description": "Gangotri is origin of River Ganga, one of Char Dham. Ganga Aarti evening me hoti hai."},
  {"name": "Yamunotri", "location": "Uttarkashi, Uttarakhand", "state": "Uttarakhand", "deity": "Goddess Yamuna", "darshan_timings": "6 AM - 8 PM", "entry_fee": "Free", "best_time": "May - Oct", "description": "Yamunotri is origin of River Yamuna, one of Char Dham. Trek from Janki Chatti."},
  {"name": "Mansa Devi Haridwar", "location": "Haridwar, Uttarakhand", "state": "Uttarakhand", "deity": "Goddess Mansa Devi", "darshan_timings": "5 AM - 9 PM", "entry_fee": "Free", "best_time": "Year Round", "description": "Mansa Devi Temple Haridwar hill par hai. Ropeway se jate hai. Ganga Aarti Har Ki Pauri pe hoti hai."},

  # --- MAHARASHTRA ---
  {"name": "Shirdi Sai Baba", "location": "Shirdi, Maharashtra", "state": "Maharashtra", "deity": "Sai Baba", "darshan_timings": "4 AM - 11 PM", "entry_fee": "Free", "best_time": "Oct - Mar", "description": "Shirdi Sai Baba Samadhi Mandir. Kakad Aarti 4:30 AM, Madhyanh 12 PM, Dhoop 6:30 PM, Shej 10:30 PM. Dwarkamai, Chavadi, Lendi Baug paas me."},
  {"name": "Trimbakeshwar", "location": "Nashik, Maharashtra", "state": "Maharashtra", "deity": "Lord Shiva", "darshan_timings": "5:30 AM - 9 PM", "entry_fee": "Free", "best_time": "Oct - Mar", "description": "Trimbakeshwar is one of 12 Jyotirlingas. Godavari origin. Kumbh Mela yaha lagta hai. Nashik se 28 km."},
  {"name": "Siddhivinayak", "location": "Mumbai, Maharashtra", "state": "Maharashtra", "deity": "Lord Ganesha", "darshan_timings": "5:30 AM - 9:50 PM", "entry_fee": "Free", "best_time": "Year Round", "description": "Siddhivinayak Temple Dadar Mumbai. Kakad Aarti 5:30 AM. Tuesday sabse crowded."},
  {"name": "Grishneshwar", "location": "Ellora, Maharashtra", "state": "Maharashtra", "deity": "Lord Shiva", "darshan_timings": "5:30 AM - 9 PM", "entry_fee": "Free", "best_time": "Oct - Mar", "description": "Grishneshwar is 12th Jyotirlinga near Ellora Caves. Aurangabad se 30 km."},
  {"name": "Bhimashankar", "location": "Pune, Maharashtra", "state": "Maharashtra", "deity": "Lord Shiva", "darshan_timings": "5 AM - 9 PM", "entry_fee": "Free", "best_time": "Jun - Feb", "description": "Bhimashankar is one of 12 Jyotirlingas. Bhima river origin. Pune se 110 km."},

  # --- UTTAR PRADESH ---
  {"name": "Kashi Vishwanath", "location": "Varanasi, Uttar Pradesh", "state": "Uttar Pradesh", "deity": "Lord Shiva", "darshan_timings": "3 AM - 11 PM", "entry_fee": "Free", "best_time": "Nov - Feb", "description": "Kashi Vishwanath is one of 12 Jyotirlingas on banks of Ganga. Mangla Aarti 3 AM, Ganga Aarti Dashashwamedh Ghat 7 PM."},
  {"name": "Ayodhya Ram Mandir", "location": "Ayodhya, Uttar Pradesh", "state": "Uttar Pradesh", "deity": "Lord Ram", "darshan_timings": "7 AM - 11 PM", "entry_fee": "Free", "best_time": "Oct - Mar", "description": "Ayodhya Ram Mandir me Ram Lalla darshan. Saryu Ghat, Hanuman Garhi, Kanak Bhavan paas me."},
  {"name": "Krishna Janmabhoomi Mathura", "location": "Mathura, Uttar Pradesh", "state": "Uttar Pradesh", "deity": "Lord Krishna", "darshan_timings": "5 AM - 9 PM", "entry_fee": "Free", "best_time": "Oct - Mar", "description": "Krishna Janmabhoomi Mathura - Lord Krishna ka janm sthan. Braj me Chhappan Bhog famous hai."},
  {"name": "Banke Bihari Vrindavan", "location": "Vrindavan, Uttar Pradesh", "state": "Uttar Pradesh", "deity": "Lord Krishna", "darshan_timings": "7 AM - 12 PM, 5 PM - 9 PM", "entry_fee": "Free", "best_time": "Oct - Mar", "description": "Banke Bihari Temple Vrindavan Braj me. Shahi Malpua Prasad famous hai."},

  # --- GUJARAT ---
  {"name": "Somnath", "location": "Somnath, Gujarat", "state": "Gujarat", "deity": "Lord Shiva", "darshan_timings": "6 AM - 9 PM", "entry_fee": "Free", "best_time": "Oct - Mar", "description": "Somnath is first of 12 Jyotirlingas. Evening Aarti 7 PM, Light & Sound Show 8 PM."},
  {"name": "Dwarkadhish", "location": "Dwarka, Gujarat", "state": "Gujarat", "deity": "Lord Krishna", "darshan_timings": "6:30 AM - 9:30 PM", "entry_fee": "Free", "best_time": "Oct - Mar", "description": "Dwarkadhish is one of Char Dham. Bet Dwarka boat se jana padta hai. Nageshwar Jyotirlinga paas me."},
  {"name": "Nageshwar", "location": "Dwarka, Gujarat", "state": "Gujarat", "deity": "Lord Shiva", "darshan_timings": "5 AM - 9 PM", "entry_fee": "Free", "best_time": "Oct - Mar", "description": "Nageshwar is one of 12 Jyotirlingas near Dwarka. 25 meter unchi Shiva statue."},
  {"name": "Girnar Jain Temple", "location": "Junagadh, Gujarat", "state": "Gujarat", "deity": "Lord Neminath", "darshan_timings": "6 AM - 8 PM", "entry_fee": "Free", "best_time": "Oct - Mar", "description": "Girnar Jain Temple on Girnar Hills, Junagadh. Dedicated to Lord Neminath, 22nd Tirthankara."},

  # --- MADHYA PRADESH ---
  {"name": "Mahakaleshwar Ujjain", "location": "Ujjain, Madhya Pradesh", "state": "Madhya Pradesh", "deity": "Lord Shiva", "darshan_timings": "4 AM - 11 PM", "entry_fee": "Free", "best_time": "Oct - Mar", "description": "Mahakaleshwar is one of 12 Jyotirlingas, only south-facing. Famous Bhasma Aarti 4 AM."},
  {"name": "Omkareshwar", "location": "Khandwa, Madhya Pradesh", "state": "Madhya Pradesh", "deity": "Lord Shiva", "darshan_timings": "5 AM - 9:30 PM", "entry_fee": "Free", "best_time": "Oct - Mar", "description": "Omkareshwar is one of 12 Jyotirlingas on Narmada river. Narmada Parikrama yaha se shuru hoti hai."},

  # --- ANDHRA PRADESH / TAMIL NADU / ODISHA ---
  {"name": "Tirupati Balaji", "location": "Tirupati, Andhra Pradesh", "state": "Andhra Pradesh", "deity": "Lord Venkateswara", "darshan_timings": "3 AM - 9 PM", "entry_fee": "Free, Special Darshan Rs 300", "best_time": "Sep - Feb", "description": "Tirupati Balaji is one of richest and most visited temples. Suprabhatam Seva 3 AM. Laddu Prasad famous."},
  {"name": "Mallikarjuna Srisailam", "location": "Srisailam, Andhra Pradesh", "state": "Andhra Pradesh", "deity": "Lord Shiva", "darshan_timings": "4:30 AM - 9 PM", "entry_fee": "Free", "best_time": "Oct - Mar", "description": "Mallikarjuna Srisailam is one of 12 Jyotirlingas on Krishna river."},
  {"name": "Meenakshi Amman", "location": "Madurai, Tamil Nadu", "state": "Tamil Nadu", "deity": "Goddess Meenakshi", "darshan_timings": "5 AM - 9:30 PM", "entry_fee": "Free", "best_time": "Oct - Mar", "description": "Meenakshi Amman Temple Madurai. 14 Gopuram famous."},
  {"name": "Rameshwaram", "location": "Rameshwaram, Tamil Nadu", "state": "Tamil Nadu", "deity": "Lord Shiva", "darshan_timings": "5 AM - 9 PM", "entry_fee": "Free", "best_time": "Oct - Apr", "description": "Rameshwaram is one of 12 Jyotirlingas and Char Dham. 22 teerth kund me snan karke darshan hota hai."},
  {"name": "Palani Murugan", "location": "Palani, Tamil Nadu", "state": "Tamil Nadu", "deity": "Lord Murugan", "darshan_timings": "5 AM - 9 PM", "entry_fee": "Free", "best_time": "Oct - Mar", "description": "Palani Murugan Temple - Third Arupadai Veedu of Murugan. Panchamirtham Prasad famous. Thai Poosam festival."},
  {"name": "Puri Jagannath", "location": "Puri, Odisha", "state": "Odisha", "deity": "Lord Jagannath", "darshan_timings": "5 AM - 10 PM", "entry_fee": "Free", "best_time": "Oct - Mar", "description": "Puri Jagannath is one of Char Dham. Rath Yatra famous. Mahaprasad available."},

  # --- RAJASTHAN / JHARKHAND / ASSAM / WB / PUNJAB / BIHAR / KARNATAKA ---
  {"name": "Khatu Shyam", "location": "Sikar, Rajasthan", "state": "Rajasthan", "deity": "Baba Khatu Shyam", "darshan_timings": "5 AM - 10 PM", "entry_fee": "Free", "best_time": "Oct - Mar", "description": "Khatu Shyam Ji temple Sikar Rajasthan. Falgun Mela famous. Nishan Yatra hoti hai."},
  {"name": "Salasar Balaji", "location": "Churu, Rajasthan", "state": "Rajasthan", "deity": "Lord Hanuman", "darshan_timings": "4 AM - 10 PM", "entry_fee": "Free", "best_time": "Oct - Mar", "description": "Salasar Balaji Hanuman temple. Tuesday aur Saturday crowded."},
  {"name": "Baidyanath Deoghar", "location": "Deoghar, Jharkhand", "state": "Jharkhand", "deity": "Lord Shiva", "darshan_timings": "4 AM - 9 PM", "entry_fee": "Free", "best_time": "Jul - Aug Shravan", "description": "Baidyanath is one of 12 Jyotirlingas. Shravan me Kanwar Yatra aati hai."},
  {"name": "Kamakhya", "location": "Guwahati, Assam", "state": "Assam", "deity": "Goddess Kamakhya", "darshan_timings": "5:30 AM - 9 PM", "entry_fee": "Free", "best_time": "Oct - Apr", "description": "Kamakhya is one of 51 Shaktipeeth. Ambubachi Mela famous."},
  {"name": "Dakshineswar", "location": "Kolkata, West Bengal", "state": "West Bengal", "deity": "Goddess Kali", "darshan_timings": "6 AM - 8:30 PM", "entry_fee": "Free", "best_time": "Oct - Mar", "description": "Dakshineswar Kali Temple Hooghly river par. Belur Math boat se jate hai."},
  {"name": "Kalighat", "location": "Kolkata, West Bengal", "state": "West Bengal", "deity": "Goddess Kali", "darshan_timings": "5 AM - 9 PM", "entry_fee": "Free", "best_time": "Oct - Mar", "description": "Kalighat is one of 51 Shaktipeeth in Kolkata."},
  {"name": "Golden Temple", "location": "Amritsar, Punjab", "state": "Punjab", "deity": "Guru Granth Sahib", "darshan_timings": "2:30 AM - 10 PM", "entry_fee": "Free", "best_time": "Oct - Mar", "description": "Golden Temple - Harmandir Sahib. Langar 24 hours. Jallianwala Bagh paas me."},
  {"name": "Jal Mandir Pawapuri", "location": "Pawapuri, Bihar", "state": "Bihar", "deity": "Lord Mahavira", "darshan_timings": "6 AM - 8 PM", "entry_fee": "Free", "best_time": "Oct - Mar", "description": "Jal Mandir Pawapuri - Lord Mahavira Nirvana sthal. Nirvana Mahotsav Diwali pe 151 kg Nirvana Ladoo chadhaya jata hai."},
  {"name": "Shravanabelagola", "location": "Hassan, Karnataka", "state": "Karnataka", "deity": "Lord Bahubali", "darshan_timings": "6 AM - 6 PM", "entry_fee": "Free", "best_time": "Oct - Mar", "description": "Shravanabelagola Vindhyagiri Hills par. Bahubali statue famous."},
]

darshans = [
  {"temple": "Tirupati Balaji", "state": "Andhra Pradesh", "type": "Sarva Darshan", "price": 0, "duration": "4-6 hours"},
  {"temple": "Tirupati Balaji", "state": "Andhra Pradesh", "type": "Special Entry Darshan", "price": 300, "duration": "2-3 hours"},
  {"temple": "Shirdi Sai Baba", "state": "Maharashtra", "type": "Free Darshan", "price": 0, "duration": "1-2 hours"},
  {"temple": "Kedarnath Dham", "state": "Uttarakhand", "type": "General Darshan", "price": 0, "duration": "2-3 hours"},
  {"temple": "Kashi Vishwanath", "state": "Uttar Pradesh", "type": "Sugam Darshan", "price": 300, "duration": "1-2 hours"},
  {"temple": "Mahakaleshwar Ujjain", "state": "Madhya Pradesh", "type": "Bhasma Aarti", "price": 0, "duration": "2 hours"},
]

pujas = [
  {"temple": "Ayodhya Ram Mandir", "state": "Uttar Pradesh", "name": "Sunderkand Paath Ayodhya", "description": "Sunderkand Paath Ayodhya me Pandit Ji dwara naam-gotra sankalp ke saath."},
  {"temple": "Kashi Vishwanath", "state": "Uttar Pradesh", "name": "Shiv Rudrabhishek - Kashi", "description": "Kashi me Shiv Rudrabhishek. Health aur peace ke liye."},
  {"temple": "Kedarnath Dham", "state": "Uttarakhand", "name": "Shiv Rudrabhishek - Kedarnath", "description": "Kedarnath Dham me Rudrabhishek."},
  {"temple": "Badrinath", "state": "Uttarakhand", "name": "Badrinath Maha Abhishek Puja", "description": "Badrinath me Maha Abhishek, Panchamrut se."},
  {"temple": "Kashi Vishwanath", "state": "Uttar Pradesh", "name": "Panchamrut Abhishek", "description": "Doodh, Dahi, Ghee, Shahad, Gangajal se Abhishek."},
  {"temple": "Kashi Vishwanath", "state": "Uttar Pradesh", "name": "Shodashopachar Puja", "description": "16 upcharon se sampurna puja."},
  {"temple": "Shirdi Sai Baba", "state": "Maharashtra", "name": "Maha Lakshmi Puja", "description": "Maha Lakshmi Puja dhan aur vyapar vriddhi ke liye."},
]

chadhavas = [
  {"temple": "Kashi Vishwanath", "state": "Uttar Pradesh", "name": "Kashi Vishwanath Chadhava", "description": "Bel Patra, Gangajal, Doodh, Phool Chadhava Pandit Ji dwara."},
  {"temple": "Tirupati Balaji", "state": "Andhra Pradesh", "name": "Tirupati Balaji Chadhava", "description": "Tulsi, Phool aur Vastrabhishek Chadhava."},
  {"temple": "Shirdi Sai Baba", "state": "Maharashtra", "name": "Shirdi Sai Chadhava", "description": "Chadar, Phool Mala aur Prasad Chadhava."},
  {"temple": "Mahakaleshwar Ujjain", "state": "Madhya Pradesh", "name": "Mahakal Bhasma Chadhava", "description": "Bhasma, Bel Patra aur Jal Chadhava Bhasma Aarti me."},
  {"temple": "Khatu Shyam", "state": "Rajasthan", "name": "Khatu Shyam Chadhava", "description": "Nishan, Phool aur Itra Chadhava."},
  {"temple": "General", "state": "All India", "name": "Basic Chadava - Rs 500", "description": "General pooja offering - conducted in temple hall with standard rituals."},
  {"temple": "General", "state": "All India", "name": "Special Chadava - Rs 750", "description": "Improved comfort - pooja in A/C hall closer to main temple."},
  {"temple": "General", "state": "All India", "name": "Deluxe Chadava - Rs 1500", "description": "Priority offering - pooja near Dwajasthambham mandapam."},
  {"temple": "General", "state": "All India", "name": "Premium Chadava - Rs 2500", "description": "Performed inside Kalyana Mandapam."},
  {"temple": "General", "state": "All India", "name": "VIP Chadava - Rs 5000", "description": "Exclusive access - pooja near Sahasra Linga with personalized sankalp."},
]

prasadams = [
  {"temple": "Tirupati Balaji", "state": "Andhra Pradesh", "name": "Tirupati Balaji Laddu", "description": "Tirupati ka famous Laddu Prasad. Home delivery available."},
  {"temple": "Kashi Vishwanath", "state": "Uttar Pradesh", "name": "Kashi Vishwanath Prasad", "description": "Kashi ka Prasad - Peda aur Vibhuti. Mandir se seedha ghar."},
  {"temple": "Ganga Aarti", "state": "Uttar Pradesh", "name": "Ganga Aarti Panchmewa Prasad", "description": "Panchmewa Prasad - Kaju, Badam, Kishmish, Makhana, Mishri. Haridwar, Rishikesh, Varanasi Ganga Aarti ka."},
  {"temple": "Shirdi Sai Baba", "state": "Maharashtra", "name": "Shirdi Sai Prasad", "description": "Shirdi Sai Baba ka Udi aur Prasad."},
  {"temple": "Badrinath", "state": "Uttarakhand", "name": "Badrinath Prasad", "description": "Badrinath Dham ka Tulsi aur Chandan Prasad."},
  {"temple": "Jal Mandir Pawapuri", "state": "Bihar", "name": "Nirvana Ladoo - Pawapuri", "description": "Jal Mandir Pawapuri ka Nirvana Ladoo. Moksha ka prateek. Nirvana Mahotsav pe 151 kg Ladoo."},
  {"temple": "Krishna Janmabhoomi Mathura", "state": "Uttar Pradesh", "name": "Makhan Mishri - Mathura", "description": "Krishna Janmabhoomi ka Makhan Mishri Prasad. Braj ki mithas."},
  {"temple": "Banke Bihari Vrindavan", "state": "Uttar Pradesh", "name": "Chhappan Bhog and Shahi Malpua", "description": "Braj tradition ka Chhappan Bhog - 56 dishes, Shahi Malpua ke saath."},
  {"temple": "Girnar Jain Temple", "state": "Gujarat", "name": "Girnar Jain Prasadam", "description": "Girnar Hills Neminath Jain Temple ka Prasadam. Junagadh Gujarat."},
  {"temple": "Palani Murugan", "state": "Tamil Nadu", "name": "Panchamirtham - Palani", "description": "Palani ka famous Panchamirtham Prasad."},
  {"temple": "General", "state": "All India", "name": "Dry Fruit Prasad - Rs 1101", "description": "Premium dry fruit pack offered & shipped with blessings."},
  {"temple": "General", "state": "All India", "name": "Seva Combo - Shraddha Pack Rs 501", "description": "Flowers + Mor Pankh + Prasad combo."},
]

yatra_packages = [
  {"name": "Kedarnath Short Trip", "temple": "Kedarnath Dham", "state": "Uttarakhand", "duration": "2 Nights / 3 Days", "description": "Quick Darshan package. Helicopter or trek assistance. Contact: +91 93119 73199"},
  {"name": "Kedarnath Standard", "temple": "Kedarnath Dham", "state": "Uttarakhand", "duration": "4 Nights / 5 Days", "description": "Relaxed itinerary with Triyuginarayan and Guptkashi. Contact: +91 93119 73199"},
  {"name": "Kedarnath Extended", "temple": "Kedarnath Dham", "state": "Uttarakhand", "duration": "8 Nights / 9 Days", "description": "Comprehensive tour including surrounding spiritual sites. Contact: +91 93119 73199"},
  {"name": "Kedarnath Complete", "temple": "Kedarnath Dham", "state": "Uttarakhand", "duration": "10 Nights / 11 Days", "description": "Full spiritual immersion with Panch Kedar sites. Contact: +91 93119 73199"},
  {"name": "Complete Char Dham", "temple": "Char Dham", "state": "Uttarakhand", "duration": "8-12 Days Custom", "description": "Yamunotri, Gangotri, Kedarnath, Badrinath. Contact: +91 93119 73199"},
  {"name": "Kedarnath + Badrinath", "temple": "Kedarnath + Badrinath", "state": "Uttarakhand", "duration": "5 Nights / 6 Days", "description": "Two most revered Himalayan shrines. Contact: +91 93119 73199"},
  {"name": "Badrinath Yatra", "temple": "Badrinath", "state": "Uttarakhand", "duration": "3 Nights / 4 Days", "description": "Badrinath darshan, Mana Village and Himalayan stays. Contact: +91 93119 73199"},
  {"name": "Yamunotri + Gangotri", "temple": "Yamunotri + Gangotri", "state": "Uttarakhand", "duration": "4 Nights / 5 Days", "description": "Five-day pilgrimage to both Dhams from Haridwar. Contact: +91 93119 73199"},
  {"name": "Haridwar & Rishikesh", "temple": "Haridwar", "state": "Uttarakhand", "duration": "2 Nights / 3 Days", "description": "Ganga Aarti, sacred temples, ashrams and riverfront sights. Contact: +91 93119 73199"},
  {"name": "Shirdi & Shani Darshan", "temple": "Shirdi Sai Baba", "state": "Maharashtra", "duration": "3 Nights / 4 Days", "description": "Day 1: Samadhi Mandir Darshan. Day 2: Kakad Aarti + Shani Shingnapur. Day 3: Dwarkamai, Chavadi. Day 4: Holy Bath departure. Contact: +91 93119 73199"},
  {"name": "Shirdi & Trimbakeshwar", "temple": "Shirdi Sai Baba", "state": "Maharashtra", "duration": "4 Nights / 5 Days", "description": "Sai Darshan, Gurusthan, Lendi Baug + Trimbakeshwar Jyotirlinga + Panchvati. Contact: +91 93119 73199"},
  {"name": "Maharashtra Spiritual Grand Tour", "temple": "Shirdi Sai Baba", "state": "Maharashtra", "duration": "6 Nights / 7 Days", "description": "Shirdi + Grishneshwar + Ellora + Trimbakeshwar + Nashik. Contact: +91 93119 73199"},
  {"name": "Badrinath Yatra", "temple": "Badrinath", "state": "Uttarakhand", "duration": "3 Nights / 4 Days", "description": "Badrinath Temple darshan, Mana Village. Contact: +91 93119 73199"},
]

aartis = [
  {"temple": "Kashi Vishwanath", "state": "Uttar Pradesh", "name": "Ganga Aarti - Dashashwamedh Ghat", "timing": "7 PM", "description": "Ganga Aarti har shaam 7 PM. VIP viewing available."},
  {"temple": "Mahakaleshwar Ujjain", "state": "Madhya Pradesh", "name": "Bhasma Aarti", "timing": "4 AM", "description": "Bhasma Aarti Mahakal ki sabse famous aarti."},
  {"temple": "Shirdi Sai Baba", "state": "Maharashtra", "name": "Kakad Aarti", "timing": "4:30 AM", "description": "Kakad Aarti subah 4:30 AM Samadhi Mandir me."},
  {"temple": "Somnath", "state": "Gujarat", "name": "Evening Aarti", "timing": "7 PM", "description": "Somnath Evening Aarti 7 PM + Light & Sound Show 8 PM."},
]

for coll in ['temples','darshans','pujas','chadhavas','prasadams','Yatra_packages','aartis']:
    db[coll].delete_many({})

db['temples'].insert_many(temples)
db['darshans'].insert_many(darshans)
db['pujas'].insert_many(pujas)
db['chadhavas'].insert_many(chadhavas)
db['prasadams'].insert_many(prasadams)
db['Yatra_packages'].insert_many(yatra_packages)
db['aartis'].insert_many(aartis)

print("Ho gaya! temples:", db['temples'].count_documents({}))
print("darshans:", db['darshans'].count_documents({}))
print("pujas:", db['pujas'].count_documents({}))
print("chadhavas:", db['chadhavas'].count_documents({}))
print("prasadams:", db['prasadams'].count_documents({}))
print("Yatra_packages:", db['Yatra_packages'].count_documents({}))
print("aartis:", db['aartis'].count_documents({}))