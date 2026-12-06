#Readme

Start the databases (skip this if the containers are already up): 
```
docker compose up -d
```

Start the API (leave this terminal open): 
```
py -m uvicorn api:app --app-dir app --port 8000
```

Start the website (in a second terminal): 
```
npm run dev --prefix app/web
```

